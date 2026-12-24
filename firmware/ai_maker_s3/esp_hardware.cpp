#include "esp_hardware.h"
#include "teaching_reset.h"
#include "recovery_image.h"
#include <esp_system.h>
#include <esp32-hal-periman.h>
#include <soc/soc_caps.h>
#include <driver/gpio.h>
#include <driver/ledc.h>
#include <esp_adc/adc_oneshot.h>

#if !CONFIG_IDF_TARGET_ESP32S3
#error "This hardware adapter targets ESP32-S3 only"
#endif

static_assert(SOC_LEDC_CHANNEL_NUM >= 8, "Eight LEDC channels are required");

namespace ai_maker {
void EspHardware::begin() {
  char boot[24];
  snprintf(boot, sizeof(boot), "%08lx-%08lx", static_cast<unsigned long>(esp_random()),
           static_cast<unsigned long>(esp_random()));
  boot_id_ = boot;
  preferences_open_ = preferences_.begin("ai-maker-v1", false);
  storage_ready_ = preferences_open_ && recoverTeachingReset(preferences_);
  wireless_.begin(storage_ready_ ? preferences_.getString("wireless", "").c_str() : "storage unavailable");
  clock_.configure(ClockSpec{});
  analogReadResolution(12);
}

bool EspHardware::wirelessAvailable() const {
  return true;
}

std::string EspHardware::loadWirelessProfile() {
  if (!storage_ready_) return "storage unavailable";
  return preferences_.getString("wireless", "").c_str();
}

bool EspHardware::saveWirelessProfile(const std::string& profile) {
  return storage_ready_ && profile.size() <= 256 &&
      preferences_.putString("wireless", profile.c_str()) == profile.size();
}

std::string EspHardware::loadWirelessIndicator() {
  if (!storage_ready_) return "storage unavailable";
  return preferences_.getString("wireless_led", "").c_str();
}

bool EspHardware::saveWirelessIndicator(const std::string& settings) {
  return storage_ready_ && settings.size() <= 256 &&
      preferences_.putString("wireless_led", settings.c_str()) == settings.size();
}

bool EspHardware::resetUserData(bool keep_wifi) {
  // A transient startup replay failure must not prevent an explicit retry.
  // Normal load/save remains blocked until the complete reset succeeds.
  if (!preferences_open_) return false;
  storage_ready_ = resetTeachingData(preferences_, keep_wifi);
  return storage_ready_;
}

bool EspHardware::validateOriginalFirmware() { return validateOriginalTeachingFirmware(); }
bool EspHardware::selectOriginalFirmware() { return selectOriginalTeachingFirmware(); }

void EspHardware::serviceRestart() {
  if (!restart_requested_) return;
  // loop() calls this only after Serial.println has queued the full reply.
  Serial.flush();
  delay(100);
  ESP.restart();
}

std::string EspHardware::loadState() {
  if (!storage_ready_) return "storage unavailable";  // Core enters maintenance.
  return preferences_.getString("state", "").c_str();
}

#ifdef AI_MAKER_UNIFIED_BOARD
bool EspHardware::loadVoiceAssistant(std::string& settings) {
  if (!storage_ready_) return false;
  settings = preferences_.getString("voice_assistant", "").c_str();
  return settings.size() <= kMaxVoiceSettingsBytes;
}

bool EspHardware::saveVoiceAssistant(const std::string& settings) {
  if (!storage_ready_ || settings.size() > kMaxVoiceSettingsBytes) return false;
  if (settings.empty()) return !preferences_.isKey("voice_assistant") || preferences_.remove("voice_assistant");
  return preferences_.putString("voice_assistant", settings.c_str()) == settings.size();
}
#endif

bool EspHardware::loadClock(std::string& settings) {
  if (!storage_ready_) return false;
  if (!preferences_.isKey("clock")) { settings.clear(); return true; }
  settings = preferences_.getString("clock", "").c_str();
  return !settings.empty() && settings.size() <= 256;
}

bool EspHardware::saveClock(const std::string& settings) {
  if (!storage_ready_) return false;
  if (settings.empty()) return !preferences_.isKey("clock") || preferences_.remove("clock");
  return settings.size() <= 256 && preferences_.putString("clock", settings.c_str()) == settings.size();
}

bool EspHardware::saveState(const std::string& state) {
  if (!storage_ready_ || state.empty() || state.size() > kMaxStateBytes) return false;
  // One NVS value contains mapping, revision and maintenance state together.
  return preferences_.putString("state", state.c_str()) == state.size();
}

std::string EspHardware::loadProgramState() {
  if (!storage_ready_) return "storage unavailable";
  return preferences_.getString("program", "").c_str();
}

bool EspHardware::saveProgramState(const std::string& state) {
  if (!storage_ready_ || state.empty() || state.size() > 3584) return false;
  // A single independent NVS value contains the program and its boot policy.
  // Never erase the namespace, existing mappings or saved screen pages.
  return preferences_.putString("program", state.c_str()) == state.size();
}

std::string EspHardware::loadPageSlot(int slot) {
  if (!storage_ready_ || slot < 0 || slot > 1) return "";
  const char* key = slot == 0 ? "page0" : "page1";
  const size_t length = preferences_.getBytesLength(key);
  if (!length || length > kMaxPageProjectBytes) return "";
  std::string result(length, '\0');
  return preferences_.getBytes(key, &result[0], length) == length ? result : "";
}

bool EspHardware::savePageSlot(int slot, const std::string& data) {
  if (!storage_ready_ || slot < 0 || slot > 1 || data.empty() || data.size() > kMaxPageProjectBytes) return false;
  // NVS strings are limited to 4000 bytes; page packages use bounded blobs.
  return preferences_.putBytes(slot == 0 ? "page0" : "page1", data.data(), data.size()) == data.size();
}

bool EspHardware::erasePageSlot(int slot) {
  if (!storage_ready_ || slot < 0 || slot > 1) return false;
  const char* key = slot == 0 ? "page0" : "page1";
  return !preferences_.isKey(key) || preferences_.remove(key);
}

bool EspHardware::attach(int pin, bool servo, int frequency_hz, int resolution_bits) {
  const int first = servo ? 4 : 0;
  const int end = servo ? 8 : 4;
  for (int channel = first; channel < end; ++channel) if (channels_[channel] == pin) return true;
  for (int channel = first; channel < end; ++channel) {
    if (channels_[channel] != -1) continue;
    if (!ledcAttachChannel(pin, frequency_hz, resolution_bits, channel)) return false;
    channels_[channel] = pin;
    if (!ledcWrite(pin, 0)) { releasePin(pin); return false; }
    return true;
  }
  return false;
}

void EspHardware::releasePin(int pin) {
  for (auto& assigned : channels_) {
    if (assigned != pin) continue;
    ledcWrite(pin, 0);
    ledcDetach(pin);
    assigned = -1;
  }
  pinMode(pin, INPUT);  // Release signal; external servo power stays connected.
}

bool EspHardware::configurePin(int pin, PinMode mode, int initial) {
  const auto gpio = static_cast<gpio_num_t>(pin);
  uint8_t arduino_mode;
  switch (mode) {
    case PinMode::Input: arduino_mode = INPUT; break;
    case PinMode::InputPullup: arduino_mode = INPUT_PULLUP; break;
    case PinMode::InputPulldown: arduino_mode = INPUT_PULLDOWN; break;
    case PinMode::Output:
    case PinMode::OutputOpenDrain:
      // Preload the latch before enabling either kind of digital output.
      if (gpio_set_level(gpio, initial) != ESP_OK) return false;
      arduino_mode = mode == PinMode::OutputOpenDrain ? OUTPUT_OPEN_DRAIN : OUTPUT;
      break;
    default: return false;
  }
  pinMode(pin, arduino_mode);  // Keeps Arduino's peripheral ownership in sync.
  gpio_io_config_t config{};
  return perimanGetPinBus(pin, ESP32_BUS_TYPE_GPIO) != nullptr &&
         gpio_get_io_config(gpio, &config) == ESP_OK && config.ie &&
         config.oe == (mode == PinMode::Output || mode == PinMode::OutputOpenDrain) &&
         config.od == (mode == PinMode::OutputOpenDrain) &&
         config.pu == (mode == PinMode::InputPullup) && config.pd == (mode == PinMode::InputPulldown);
}

bool EspHardware::writeDigital(int pin, int value) {
  return perimanGetPinBus(pin, ESP32_BUS_TYPE_GPIO) != nullptr &&
         gpio_set_level(static_cast<gpio_num_t>(pin), value) == ESP_OK;
}
int EspHardware::readDigital(int pin) { return digitalRead(pin); }
int EspHardware::measureEcho(int trigger_pin, int echo_pin, int timeout_us) {
  // A high line before the trigger cannot be the echo of this measurement.
  if (readDigital(echo_pin) != LOW) return 0;
  delayMicroseconds(2);
  if (!writeDigital(trigger_pin, HIGH)) return -1;
  delayMicroseconds(10);
  if (!writeDigital(trigger_pin, LOW)) return -1;
  const auto echo_us = pulseIn(echo_pin, HIGH, timeout_us);
  return echo_us <= static_cast<unsigned long>(timeout_us) ? static_cast<int>(echo_us) : 0;
}
int EspHardware::readAdc(int pin) {
  adc_unit_t unit;
  adc_channel_t channel;
  if (adc_oneshot_io_to_channel(pin, &unit, &channel) != ESP_OK) return -1;
  adc_oneshot_unit_handle_t handle = nullptr;
  adc_oneshot_unit_init_cfg_t unit_config{};
  unit_config.unit_id = unit;
  if (adc_oneshot_new_unit(&unit_config, &handle) != ESP_OK) return -1;
  adc_oneshot_chan_cfg_t channel_config{};
  channel_config.atten = ADC_ATTEN_DB_12;
  channel_config.bitwidth = ADC_BITWIDTH_12;
  int raw = -1;
  const bool configured = adc_oneshot_config_channel(handle, channel, &channel_config) == ESP_OK;
  const bool read = configured && adc_oneshot_read(handle, channel, &raw) == ESP_OK;
  const bool released = adc_oneshot_del_unit(handle) == ESP_OK;
  // ADC can disable the digital input path. Restore the Core's plain-input mode.
  pinMode(pin, INPUT);
  return read && released ? raw : -1;
}
bool EspHardware::configurePwm(int pin, int frequency_hz, PwmTiming& timing) {
  const int bits = ledc_find_suitable_duty_resolution(getXtalFrequencyMhz() * 1000000U, frequency_hz);
  if (bits == 0 || !attach(pin, false, frequency_hz, bits)) return false;
  // Arduino's periman LEDC registration stores the timer as its bus channel.
  const int timer = perimanGetPinBusChannel(pin);
  if (timer < 0 || timer >= SOC_LEDC_TIMER_NUM) return false;
  const int actual_hz = ledc_get_freq(LEDC_LOW_SPEED_MODE, static_cast<ledc_timer_t>(timer));
  if (actual_hz <= 0) return false;
  timing = {actual_hz, bits};
  return true;
}
bool EspHardware::writePwm(int pin, double duty, int resolution_bits) {
  if (duty == 100.0 && resolution_bits == SOC_LEDC_TIMER_BIT_WIDTH) {
    // A full-scale counter value overflows at the S3's maximum resolution.
    // Drive constant high through the channel's idle level instead.
    const int channel = perimanGetPinBusNum(pin);
    return channel >= 0 && channel < SOC_LEDC_CHANNEL_NUM &&
           ledc_stop(LEDC_LOW_SPEED_MODE, static_cast<ledc_channel_t>(channel), 1) == ESP_OK;
  }
  const uint32_t max_duty = (1U << resolution_bits) - 1U;
  return ledcWrite(pin, static_cast<uint32_t>(duty * max_duty / 100.0));
}
bool EspHardware::writeServo(int pin, int pulse_us) {
  if (!attach(pin, true, kServoPwmHz, kLegacyPwmResolution)) return false;
  const uint32_t duty = (static_cast<uint32_t>(pulse_us) * 16383U + 10000U) / 20000U;
  return ledcWrite(pin, duty);
}
bool EspHardware::writeLed(int red, int green, int blue) {
  return rgb_.write(red, green, blue);  // Driver result, never optical feedback.
}
}  // namespace ai_maker
