#include "device_core.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <initializer_list>
#include <limits>
#include <vector>

namespace ai_maker {
namespace {
constexpr int kMinPwmHz = 50;
constexpr int kMaxPwmHz = 100000;
// Keep one timer configuration available for servos and one for backlight.
constexpr size_t kExtraPwmFrequencies = 2;

void fail(JsonDocument& reply, const char* code, const char* message) {
  reply["ok"] = false; reply["code"] = code; reply["message"] = message; reply.remove("data");
}
bool integer(JsonVariantConst value) { return value.is<int>() && !value.is<bool>(); }
bool text(JsonVariantConst value, size_t maximum) {
  if (!value.is<const char*>()) return false;
  const auto string = value.as<JsonString>();
  return string.size() > 0 && string.size() <= maximum && std::strlen(string.c_str()) == string.size();
}
bool onlyKeys(JsonObjectConst object, std::initializer_list<const char*> keys) {
  for (JsonPairConst pair : object) {
    bool found = false;
    for (const auto* key : keys) if (pair.key() == key) found = true;
    if (!found) return false;
  }
  return true;
}
bool validName(const std::string& name) {
  const auto letter = [](char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); };
  if (name.empty() || name.size() > 24 || !letter(name[0])) return false;
  for (char c : name) if (!letter(c) && !(c >= '0' && c <= '9') && c != '_') return false;
  return true;
}
bool space(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }
// Reject trailing objects/bytes: a JSONL frame must contain exactly one object.
bool singleObject(const std::string& line) {
  size_t start = 0;
  while (start < line.size() && space(line[start])) ++start;
  if (start == line.size() || line[start] != '{') return false;
  int depth = 0; bool quoted = false; bool escaped = false;
  for (size_t i = start; i < line.size(); ++i) {
    const char c = line[i];
    if (quoted) {
      if (escaped) escaped = false;
      else if (c == '\\') escaped = true;
      else if (c == '"') quoted = false;
    } else if (c == '"') quoted = true;
    else if (c == '{' || c == '[') ++depth;
    else if (c == '}' || c == ']') {
      if (--depth == 0) {
        for (++i; i < line.size(); ++i) if (!space(line[i])) return false;
        return true;
      }
      if (depth < 0) return false;
    }
  }
  return false;
}
const char* modeName(PinMode mode) {
  switch (mode) {
    case PinMode::Input: return "input";
    case PinMode::InputPullup: return "input_pullup";
    case PinMode::InputPulldown: return "input_pulldown";
    case PinMode::Output: return "output";
    case PinMode::OutputOpenDrain: return "output_open_drain";
    case PinMode::Pwm: return "pwm";
    default: return "unset";
  }
}
bool digitalOutput(PinMode mode) { return mode == PinMode::Output || mode == PinMode::OutputOpenDrain; }
bool reservedPwmFrequency(int hz) { return hz == kDefaultPwmHz || hz == kServoPwmHz; }
std::array<int, 6> displayPins(const DisplaySpec& d) { return {{d.sck, d.mosi, d.cs, d.dc, d.rst, d.backlight}}; }
bool displayPin(const DisplaySpec& d, int pin) {
  if (!d.enabled || pin < 0) return false;
  for (int assigned : displayPins(d)) if (assigned == pin) return true;
  return false;
}
bool panelSize(const std::string& panel, int& width, int& height) {
  if (panel == "st7789_240x320") { width = 240; height = 320; }
  else if (panel == "st7789_240x240") { width = height = 240; }
  else if (panel == "st7735s_128x160") { width = 128; height = 160; }
  else return false;
  return true;
}
bool validDisplayText(const std::string& value) {
  if (value.empty() || value.size() > 192) return false;
  for (size_t i = 0; i < value.size();) {
    const auto lead = static_cast<uint8_t>(value[i++]);
    uint32_t cp = lead; int extra = 0;
    if (lead >= 0xc2 && lead <= 0xdf) { cp = lead & 0x1f; extra = 1; }
    else if (lead >= 0xe0 && lead <= 0xef) { cp = lead & 0x0f; extra = 2; }
    else if (lead >= 0xf0 && lead <= 0xf4) { cp = lead & 7; extra = 3; }
    else if (lead >= 0x80) return false;
    if (i + extra > value.size()) return false;
    for (int n = 0; n < extra; ++n) {
      const auto tail = static_cast<uint8_t>(value[i++]);
      if ((tail & 0xc0) != 0x80) return false;
      cp = (cp << 6) | (tail & 0x3f);
    }
    if ((extra == 1 && cp < 0x80) || (extra == 2 && cp < 0x800) || (extra == 3 && cp < 0x10000) ||
        cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff) ||
        (cp < 0x20 && cp != '\n') || (cp >= 0x7f && cp <= 0x9f)) return false;
  }
  return true;
}
void encodeConfig(JsonObject object, const std::array<ServoSpec, kMaxServos>& servos, size_t count,
                  const DisplaySpec& display) {
  object["schema_version"] = 1;
  auto array = object["servos"].to<JsonArray>();
  for (size_t i = 0; i < count; ++i) {
    const auto& s = servos[i]; auto item = array.add<JsonObject>();
    item["name"] = s.name; item["pin"] = s.pin;
    item["min_angle"] = s.min_angle; item["max_angle"] = s.max_angle;
    item["min_pulse_us"] = s.min_pulse_us; item["max_pulse_us"] = s.max_pulse_us;
  }
  if (display.enabled) {
    auto d = object["display"].to<JsonObject>();
    d["panel"] = display.panel; d["sck"] = display.sck; d["mosi"] = display.mosi;
    d["cs"] = display.cs; d["dc"] = display.dc; d["rst"] = display.rst;
    d["backlight"] = display.backlight; d["rotation"] = display.rotation;
    d["invert"] = display.invert; d["brightness"] = display.brightness;
  }
}
}  // namespace

void DeviceCore::displaySize(const DisplaySpec& d, int& width, int& height) {
  width = height = 0;
  if (!d.enabled || !panelSize(d.panel, width, height)) return;
  if (d.rotation % 2) { const int tmp = width; width = height; height = tmp; }
}
DeviceCore::DeviceCore(Hardware& hardware) : hardware_(hardware) {}
bool DeviceCore::validPin(int pin) { return (pin >= 0 && pin <= 21) || (pin >= 26 && pin <= 48); }
bool DeviceCore::reservedPin(int pin) {
  // Conservative N16R8 board profile; other boards require an explicit review.
  return pin == 0 || pin == 3 || pin == 19 || pin == 20 || (pin >= 26 && pin <= 37) ||
         pin == 43 || pin == 44 || pin == 45 || pin == 46 || pin == kBuiltinRgbPin ||
         cameraPin(pin) || onboardSdPin(pin);
}
bool DeviceCore::adcPin(int pin) { return pin >= 1 && pin <= 20 && !reservedPin(pin); }
void DeviceCore::begin() {
  if (kOnboardCamera || kUnifiedBoard) camera_web_enabled_ = hardware_.loadCameraWebEnabled();
  if (kUnifiedBoard) loadDashboard();
  if (hardware_.wifiAvailable()) loadWifi();
  if (hardware_.clockAvailable()) loadClock();
  // WS2812 latches can outlive an MCU reset or a diagnostic app replacement.
  led_driver_ok_ = hardware_.writeLed(0, 0, 0);
  const std::string state = hardware_.loadState();
  if (state.empty()) {
    loadProgram(); loadWirelessIndicator();
    if (kUnifiedBoard) { loadCameraConfig(); loadCameraDisplay(); loadVoiceAssistant(); }
    return;
  }
  JsonDocument doc; std::array<ServoSpec, kMaxServos> next{}; DisplaySpec next_display;
  size_t count = 0; std::string error;
  const bool valid = state.size() <= kMaxLine && singleObject(state) &&
      !deserializeJson(doc, state, DeserializationOption::NestingLimit(8)) &&
      integer(doc["state_version"]) && (doc["state_version"].as<int>() == 1 || doc["state_version"].as<int>() == 2) &&
      doc["revision"].is<uint32_t>() && !doc["revision"].is<bool>() &&
      doc["maintenance"].is<bool>() && doc["config"].is<JsonObjectConst>() &&
      parseConfig(doc["config"].as<JsonObjectConst>(), next, count, next_display, error, true, true);
  if (!valid) { maintenance_ = storage_fault_ = true; return; }
  saved_servos_ = next; saved_servo_count_ = count; saved_display_ = next_display;
  revision_ = doc["revision"].as<uint32_t>(); maintenance_ = doc["maintenance"].as<bool>();
  if (!loadPagesState(doc.as<JsonObjectConst>(), doc["state_version"].as<int>())) {
    maintenance_ = storage_fault_ = true;
    return;
  }
  loadProgram();
  loadWirelessIndicator();
  if (kUnifiedBoard) { loadCameraConfig(); loadCameraDisplay(); loadVoiceAssistant(); }
  if (!maintenance_ && !program_boot_pending_) resumeDefaultPage();
  // Restoring a mapping never attaches LEDC or moves a servo.
}
bool DeviceCore::stopOutputs(bool keep_safe_outputs) {
  bool guarded_outputs_stopped = true;
  if (keep_safe_outputs) {
    for (size_t pin = 0; pin < output_guards_.size(); ++pin) {
      if (output_guards_[pin].timeout_ms && !tripOutputGuard(static_cast<int>(pin)))
        guarded_outputs_stopped = false;
    }
  }
  const bool motion_stopped = stopMotionOutputs();
  if (kUnifiedBoard) {
    stopVoiceAssistant();
    hardware_.enableDashboardCamera(false);
  }
  const bool had_camera_display = camera_display_active_ || !live_display_host_.empty();
  if (camera_display_active_) {
    hardware_.stopCameraDisplay();
    camera_display_active_ = false;
    camera_display_attempt_ms_ = camera_display_drawn_ = 0;
    camera_display_draw_total_ms_ = 0;
    camera_display_last_ = {};
  }
  live_display_host_.clear();
  live_display_lines_ = {};
  live_display_overlay_valid_ = live_display_overlay_dirty_ = false;
  live_display_overlay_drawn_ = live_display_frame_at_ = 0;
  program_running_ = program_boot_pending_ = program_waiting_ = false;
  cancelProgramTest();
  program_interactive_ = false;
  program_counter_.active = false;
  clearProgramPage();
  const bool audio_stopped = releaseAudioDevice(false);
  const bool sd_stopped = releaseSdDevice();
  const bool camera_stopped = releaseCameraDevice();
  const bool peripherals_stopped = releasePeripherals();
  bool display_stopped = true;
  if (display_active_ || !display_driver_ok_) {
    display_stopped = hardware_.releaseDisplay();
    display_driver_ok_ = display_stopped;
    if (display_stopped) display_active_ = false;
  }
  if (display_stopped) {
    if (had_camera_display) { display_ = DisplaySpec{}; display_brightness_ = 100; }
    display_rotation_override_ = -1;
    standalone_active_ = false; shown_page_.clear(); page_text_overrides_.clear();
  }
  if (wireless_indicator_.mode != WirelessIndicatorSpec::Mode::Rgb &&
      (led_[0] || led_[1] || led_[2] || !led_driver_ok_)) {
    led_driver_ok_ = hardware_.writeLed(0, 0, 0);
    if (led_driver_ok_) led_ = {{0, 0, 0}};
  }
  if (!camera_web_active_ && led_driver_ok_) camera_web_green_ = false;
  for (size_t pin = 0; pin < modes_.size(); ++pin) {
    if (modes_[pin] == PinMode::Unset || (keep_safe_outputs && output_guards_[pin].timeout_ms)) continue;
    releaseGpio(static_cast<int>(pin));
  }
  for (size_t i = 0; i < servo_count_; ++i) {
    auto& servo = servos_[i];
    if (servo.active) hardware_.releasePin(servo.pin);
    servo.active = false;
  }
  const bool indicator_stopped = applyWirelessIndicator();
  const bool stopped = motion_stopped && guarded_outputs_stopped && led_driver_ok_ && display_stopped && audio_stopped && sd_stopped &&
                       camera_stopped && indicator_stopped && peripherals_stopped;
  if (stopped) restoreProgramConfiguration();
  return stopped;
}
void DeviceCore::tick(uint32_t now_ms) {
  checkOutputGuards(now_ms);
  checkMotionTimeouts(now_ms);
  if (!session_.empty() && static_cast<uint32_t>(now_ms - last_seen_ms_) >= kLeaseMs) {
    const bool stopped = stopOutputs(true); session_.clear(); clearPageUpload(); clearAudioSession();
    program_previous_audio_ = AudioSpec{};  // Even failed cleanup cannot transfer session audio ownership.
    if (stopped) { clearSessionConfiguration(); resumeDefaultPage(); }
  }
  if (reset_pending_) return;
  if (peripherals_[static_cast<size_t>(PeripheralKind::Ir)].ready) hardware_.pollIrReceiver();
  for (size_t pin = 0; pin < input_watches_.size(); ++pin)
    if (input_watches_[pin].active()) sampleGpioInput(static_cast<int>(pin), now_ms);
  tickProgram(now_ms);
  if (program_running_ && program_.schema_version == 2 && !renderProgramPage())
    failProgram("Program page rendering failed");
  if (hardware_.wifiAvailable()) tickWifi(now_ms);
  if (camera_wifi_active_ && !camera_web_active_ && (!hardware_.wifiAvailable() || wifi_ip_.empty()))
    releaseCameraDevice();
  if (kOnboardCamera) tickCameraWeb(now_ms);
  if (kUnifiedBoard) { tickCameraDisplay(now_ms); tickDashboard(now_ms); }
  if (hardware_.clockAvailable()) tickClock(now_ms);
  if (kUnifiedBoard) tickVoiceAssistant(now_ms);
  applyWirelessIndicator();
}
ServoSpec* DeviceCore::findServo(const std::string& name) {
  for (size_t i = 0; i < servo_count_; ++i) if (servos_[i].name == name) return &servos_[i];
  return nullptr;
}
const ServoSpec* DeviceCore::servoForPin(int pin) const {
  for (size_t i = 0; i < servo_count_; ++i) if (servos_[i].pin == pin) return &servos_[i];
  return nullptr;
}
const ServoSpec* DeviceCore::savedServo(const std::string& name) const {
  for (size_t i = 0; i < saved_servo_count_; ++i)
    if (saved_servos_[i].name == name) return &saved_servos_[i];
  return nullptr;
}
std::string DeviceCore::pinOwner(int pin) const {
  if (wirelessIndicatorPin(pin) || (pin == kBuiltinRgbPin && wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb))
    return "wireless_indicator";
  if (activeCameraPin(pin)) return "camera";
  if (activeOnboardSdPin(pin)) return "sd";
  if (pinReserved(pin)) return "system";
  if (const char* peripheral = peripheralForPin(pin)) return peripheral;
  if (sdPin(pin)) return "sd";
  if (audioPin(pin)) return pin == audio_.din ? "audio:mic_in" : "audio:output";
  if (displayPin(display_, pin)) return "display";
  if (const auto* servo = servoForPin(pin)) return "servo:" + servo->name;
  if (modes_[pin] != PinMode::Unset) return "gpio";
  return "";
}
void DeviceCore::clearSessionConfiguration() {
  servos_ = {}; servo_count_ = 0; display_ = DisplaySpec{};
  display_brightness_ = 100; display_rotation_override_ = -1; clearAudioSession();
}
bool DeviceCore::displayConflict(const DisplaySpec& display, std::string& error) const {
  for (int pin : displayPins(display)) {
    if (pin < 0) continue;
    if (wirelessIndicatorPin(pin) || modes_[pin] != PinMode::Unset || servoForPin(pin) || audioPin(pin) ||
        sdPin(pin) || peripheralForPin(pin)) {
      error = "Display GPIO " + std::to_string(pin) + " is claimed by " + pinOwner(pin); return true;
    }
  }
  if (display.backlight >= 0) {
    const int pwm_pin = hardware_.backlightChannelPwmPin();
    if (pwm_pin >= 0) {
      error = "Display backlight channel is used by PWM on GPIO " + std::to_string(pwm_pin);
      return true;
    }
  }
  return false;
}
bool DeviceCore::servoConflict(const ServoSpec& servo, std::string& error) const {
  const auto* other = servoForPin(servo.pin);
  if (wirelessIndicatorPin(servo.pin) || modes_[servo.pin] != PinMode::Unset || displayPin(display_, servo.pin) || audioPin(servo.pin) || sdPin(servo.pin) ||
      peripheralForPin(servo.pin) ||
      (other && other->name != servo.name)) {
    error = "Servo GPIO " + std::to_string(servo.pin) + " is claimed by " + pinOwner(servo.pin); return true;
  }
  return false;
}
bool DeviceCore::claimSavedDisplay(std::string& error) {
  if (display_.enabled) return true;
  if (!saved_display_.enabled) { error = "Configure display first"; return false; }
  if (displayConflict(saved_display_, error)) return false;
  display_ = saved_display_; display_brightness_ = display_.brightness; return true;
}
bool DeviceCore::parseConfig(JsonObjectConst config, std::array<ServoSpec, kMaxServos>& out,
                            size_t& count, DisplaySpec& display, std::string& error,
                            bool ignore_audio, bool definitions_only) const {
  if (!onlyKeys(config, {"schema_version", "servos", "display"}) || !integer(config["schema_version"]) ||
      config["schema_version"].as<int>() != 1 || !config["servos"].is<JsonArrayConst>()) {
    error = "Expected schema_version 1 and a servos array without unknown fields"; return false;
  }
  auto array = config["servos"].as<JsonArrayConst>();
  if (array.size() > kMaxServos) { error = "At most four servos are supported"; return false; }
  count = 0;
  for (JsonVariantConst item : array) {
    if (!item.is<JsonObjectConst>() ||
        !onlyKeys(item.as<JsonObjectConst>(), {"name", "pin", "min_angle", "max_angle", "min_pulse_us", "max_pulse_us"}) ||
        !text(item["name"], 24) || !integer(item["pin"]) ||
        !integer(item["min_angle"]) || !integer(item["max_angle"]) ||
        !integer(item["min_pulse_us"]) || !integer(item["max_pulse_us"])) {
      error = "Servo configuration fields are missing or invalid"; return false;
    }
    ServoSpec next;
    next.name = item["name"].as<std::string>(); next.pin = item["pin"].as<int>();
    next.min_angle = item["min_angle"].as<int>(); next.max_angle = item["max_angle"].as<int>();
    next.min_pulse_us = item["min_pulse_us"].as<int>(); next.max_pulse_us = item["max_pulse_us"].as<int>();
    if (!validName(next.name) || !validPin(next.pin) || pinReserved(next.pin) ||
        next.min_angle < 0 || next.max_angle > 180 || next.min_angle >= next.max_angle ||
        next.min_pulse_us < 500 || next.max_pulse_us > 2500 || next.min_pulse_us >= next.max_pulse_us) {
      error = "Servo name, GPIO, angle limits or pulse calibration is invalid"; return false;
    }
    if (!definitions_only && wirelessIndicatorPin(next.pin)) { error = "RESOURCE_CONFLICT: GPIO is reserved by wireless indicator"; return false; }
    for (size_t i = 0; i < count; ++i) if (out[i].name == next.name || (!definitions_only && out[i].pin == next.pin)) {
      error = "Servo names and pins must be unique"; return false;
    }
    out[count++] = next;
  }
  display = DisplaySpec{};
  if (!config["display"].isNull()) {
    const auto d = config["display"].as<JsonObjectConst>();
    if (d.isNull() || !onlyKeys(d, {"panel", "sck", "mosi", "cs", "dc", "rst", "backlight", "rotation", "invert", "brightness"}) ||
        !text(d["panel"], 32) || !d["invert"].is<bool>()) {
      error = "Display fields are missing or invalid"; return false;
    }
    for (const auto* name : {"sck", "mosi", "cs", "dc", "rst", "backlight", "rotation", "brightness"}) {
      if (!integer(d[name])) { error = "Display numeric fields must be integers"; return false; }
    }
    display.enabled = true; display.panel = d["panel"].as<std::string>();
    display.sck = d["sck"]; display.mosi = d["mosi"]; display.cs = d["cs"];
    display.dc = d["dc"]; display.rst = d["rst"]; display.backlight = d["backlight"];
    display.rotation = d["rotation"]; display.invert = d["invert"]; display.brightness = d["brightness"];
    int width, height;
    if (!panelSize(display.panel, width, height) || display.rotation < 0 || display.rotation > 3 ||
        display.backlight < -1 || display.brightness < 0 || display.brightness > 100 ||
        (display.backlight == -1 && display.brightness != 100)) {
      error = "Unsupported panel, rotation or backlight settings"; return false;
    }
    const auto pins = displayPins(display);
    for (size_t i = 0; i < pins.size(); ++i) {
      if (i == pins.size() - 1 && pins[i] == -1) continue;
      if (!validPin(pins[i]) || pinReserved(pins[i])) { error = "Display GPIO is invalid or reserved"; return false; }
      if (!definitions_only && wirelessIndicatorPin(pins[i])) { error = "RESOURCE_CONFLICT: GPIO is reserved by wireless indicator"; return false; }
      for (size_t j = 0; j < i; ++j) if (pins[i] == pins[j]) { error = "Display GPIOs must be unique"; return false; }
      if (!definitions_only) for (size_t j = 0; j < count; ++j)
        if (pins[i] == out[j].pin) { error = "Display GPIO conflicts with servo"; return false; }
    }
  }
  if (!ignore_audio && !definitions_only && audio_.enabled) {
    for (size_t i = 0; i < count; ++i) if (audioPin(out[i].pin)) {
      error = "Servo GPIO conflicts with this session's I2S audio"; return false;
    }
    if (display.enabled) for (int pin : displayPins(display)) if (audioPin(pin)) {
      error = "Display GPIO conflicts with this session's I2S audio"; return false;
    }
  }
  return true;
}
void DeviceCore::dispatchPeripheralConfigure(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  auto data = response["data"].as<JsonObject>();
  const bool screen = op == "display.configure";
  const bool remove = op == "display.unconfigure";
  if ((!args["persist"].isUnbound() && !args["persist"].is<bool>()) ||
      (remove && !onlyKeys(args, {"persist"})) ||
      (screen && !onlyKeys(args, {"panel", "sck", "mosi", "cs", "dc", "rst", "backlight", "rotation", "invert", "brightness", "persist"})) ||
      (!screen && !remove && !onlyKeys(args, {"name", "pin", "min_angle", "max_angle", "min_pulse_us", "max_pulse_us", "persist"})))
    return fail(response, "CONFIG_INVALID", "Unknown configuration fields or invalid persist flag");
  const bool persist = args["persist"].isUnbound() ? remove : args["persist"].as<bool>();
  if (persist && revision_ == std::numeric_limits<uint32_t>::max())
    return fail(response, "CONFIG_INVALID", "Configuration revision exhausted");
  std::array<ServoSpec, kMaxServos> one_servo{}; size_t one_count = 0;
  DisplaySpec one_display; std::string error;
  if (!remove) {
    JsonDocument single;
    single["schema_version"] = 1;
    auto list = single["servos"].to<JsonArray>();
    JsonObject definition = screen ? single["display"].to<JsonObject>() : list.add<JsonObject>();
    definition.set(args); definition.remove("persist");
    if (!parseConfig(single.as<JsonObjectConst>(), one_servo, one_count, one_display, error, true, true))
      return fail(response, "CONFIG_INVALID", error.c_str());
    if (screen ? displayConflict(one_display, error) : servoConflict(one_servo[0], error))
      return fail(response, "RESOURCE_CONFLICT", error.c_str());
  }
  size_t runtime_index = servo_count_, saved_index = saved_servo_count_;
  if (!screen && !remove) {
    for (size_t i = 0; i < servo_count_; ++i) if (servos_[i].name == one_servo[0].name) runtime_index = i;
    for (size_t i = 0; i < saved_servo_count_; ++i) if (saved_servos_[i].name == one_servo[0].name) saved_index = i;
    if (runtime_index == servo_count_ && servo_count_ == kMaxServos)
      return fail(response, "RESOURCE_CONFLICT", "At most four servos can be claimed");
    if (persist && saved_index == saved_servo_count_ && saved_servo_count_ == kMaxServos)
      return fail(response, "CONFIG_INVALID", "At most four saved servo definitions are supported");
  }
  // Complete validation precedes cleanup and persistence; another GPIO must
  // never disappear merely because a component was configured afterward.
  if (screen || remove) {
    if (display_active_ || !display_driver_ok_) {
      display_driver_ok_ = hardware_.releaseDisplay();
      if (!display_driver_ok_) return fail(response, "HARDWARE_ERROR", "Old display cleanup failed; ownership retained");
    }
    display_active_ = false; display_rotation_override_ = -1; standalone_active_ = false;
    shown_page_.clear(); page_text_overrides_.clear();
  } else if (runtime_index < servo_count_ && servos_[runtime_index].active) {
    hardware_.releasePin(servos_[runtime_index].pin); servos_[runtime_index].active = false;
  }
  if (persist) {
    auto next_servos = saved_servos_; size_t next_count = saved_servo_count_;
    DisplaySpec next_display = saved_display_;
    if (screen || remove) next_display = remove ? DisplaySpec{} : one_display;
    else { next_servos[saved_index] = one_servo[0]; if (saved_index == next_count) ++next_count; }
    PageSettings next_pages = page_settings_;
    if (next_pages.startup_enabled && !pageFitsDisplay(page_project_, next_display)) next_pages.startup_enabled = false;
    if (!hardware_.saveState(stateBlob(maintenance_, revision_ + 1, next_servos, next_count, next_display, &next_pages))) {
      storage_fault_ = true;
      return fail(response, "STORAGE_ERROR", "Configuration was not saved; previous definitions and ownership retained");
    }
    saved_servos_ = next_servos; saved_servo_count_ = next_count; saved_display_ = next_display;
    page_settings_ = next_pages; ++revision_; storage_fault_ = false;
  }
  if (screen || remove) {
    display_ = remove ? DisplaySpec{} : one_display;
    display_brightness_ = display_.enabled ? display_.brightness : 100;
  } else {
    servos_[runtime_index] = one_servo[0]; if (runtime_index == servo_count_) ++servo_count_;
  }
  data["revision"] = revision_; writeConfig(data["config"].to<JsonObject>());
  data["persisted"] = persist;
}
void DeviceCore::writeConfig(JsonObject target) const { encodeConfig(target, servos_, servo_count_, display_); }
void DeviceCore::writeSavedConfig(JsonObject target) const {
  encodeConfig(target, saved_servos_, saved_servo_count_, saved_display_);
}
std::string DeviceCore::stateBlob(bool maintenance, uint32_t revision,
    const std::array<ServoSpec, kMaxServos>& servos, size_t count, const DisplaySpec& display,
    const PageSettings* pages) const {
  JsonDocument state;
  const PageSettings& saved = pages ? *pages : page_settings_;
  state["state_version"] = saved.slot >= 0 ? 2 : 1;
  state["revision"] = revision; state["maintenance"] = maintenance;
  encodeConfig(state["config"].to<JsonObject>(), servos, count, display);
  if (saved.slot >= 0) {
    auto page = state["pages"].to<JsonObject>();
    page["slot"] = saved.slot; page["crc32"] = saved.crc32;
    page["startup_enabled"] = saved.startup_enabled; page["default_page"] = saved.default_page;
  }
  std::string text; serializeJson(state, text); return text;
}
std::string DeviceCore::process(const std::string& line, uint32_t now_ms) {
  const auto started = hardware_.monotonicMs();
  tick(now_ms);
  JsonDocument request, response;
  response["kind"] = "response"; response["protocol_version"] = 1;
  response["request_id"] = ""; response["ok"] = true; response["code"] = "OK";
  if (line.size() > kMaxLine) fail(response, "LINE_TOO_LONG", "Control line exceeds 4096 bytes");
  else if (!singleObject(line) || deserializeJson(request, line, DeserializationOption::NestingLimit(24))) {
    fail(response, "INVALID_REQUEST", "Expected one complete JSON object");
  } else {
    const auto id = request["request_id"];
    if (text(id, 64)) response["request_id"] = id;
    if (!text(request["kind"], 16) || request["kind"] != "request" ||
        !text(id, 64) || !text(request["op"], 64) || !request["args"].is<JsonObjectConst>()) {
      fail(response, "INVALID_REQUEST", "kind, request_id, op and args are required");
    } else if (!integer(request["protocol_version"]) || request["protocol_version"].as<int>() != 1) {
      fail(response, "PROTOCOL_MISMATCH", "Only protocol version 1 is supported");
    } else {
      const auto dispatch_ms = now_ms + (hardware_.monotonicMs() - started);
      checkOutputGuards(dispatch_ms);
      dispatch(request.as<JsonObjectConst>(), response, dispatch_ms);
    }
  }
  checkOutputGuards(now_ms + (hardware_.monotonicMs() - started));
  std::string text; serializeJson(response, text); return text;
}
void DeviceCore::dispatch(JsonObjectConst request, JsonDocument& response, uint32_t now_ms) {
  const std::string op = request["op"].as<std::string>();
  const auto args = request["args"].as<JsonObjectConst>();
  auto data = response["data"].to<JsonObject>();
  if (op == "device.info") {
    data["firmware_family"] = "ai-maker-s3";
    data["firmware_version"] = kUnifiedBoard ? kUnifiedFirmwareVersion :
        (kOnboardCamera ? "0.12.0-dev.8-cam" : "0.12.0-dev.2");
    data["protocol_version"] = 1; data["target"] = "esp32s3";
    data["board_profile"] = onboardCamera() ? "s3-n16r8-cam-rgb48-v1" :
        std::string("s3-n16r8-rgb") + std::to_string(kBuiltinRgbPin) + "-v1";
    data["boot_id"] = hardware_.bootId();
    auto caps = data["capabilities"].to<JsonObject>();
    for (const auto* name : {"gpio", "adc", "pwm", "servo", "configurable_servo_pins"}) caps[name] = true;
    caps["builtin_led"] = true;
    caps["display"] = true; caps["configurable_display_pins"] = true; caps["display_rotation"] = true;
    caps["wireless_indicator"] = hardware_.wirelessAvailable();
    caps["wireless_indicator_colors"] = hardware_.wirelessAvailable();
    caps["session_pin_claims"] = true;
    caps["display_bitmap"] = true;
    if (kUnifiedBoard) {
    caps["standalone_hardware_tests"] = true;
      caps["camera_display"] = true;
      caps["camera_display_live"] = true;
      caps["standalone_voice"] = true;
      caps["camera_display_mirror"] = true;
      caps["camera_display_spi_clock"] = true;
      caps["display_spi_15mhz"] = true;
      caps["display_spi_benchmark"] = true;
    }
    caps["pages"] = true; caps["page_images"] = true; caps["page_startup"] = true;
    caps["audio_in"] = kAudioTransportSupported; caps["audio_out"] = kAudioTransportSupported;
    caps["i2s_audio"] = kAudioTransportSupported; caps["configurable_audio_pins"] = kAudioTransportSupported;
    caps["full_duplex_audio"] = false; data["audio_transport"] = "native-usb-required";
    caps["digital_input"] = true; caps["digital_output"] = true;
    caps["gpio_extended_output"] = true; caps["ultrasonic"] = true;
    caps["pwm_configurable"] = true;
    caps["output_guard"] = true;
    const bool motion_available = hardware_.motionAvailable();
    for (const auto* name : {"motor", "stepper", "esc"}) caps[name] = motion_available;
    caps["adc_sampling"] = true;
    caps["gpio_input_events"] = true;
    writePeripheralCapabilities(caps);
    caps["analog_input"] = true; caps["analog_output"] = false; caps["pwm_output"] = true;
    caps["pin_pagination"] = true;
    caps["standalone_program"] = true;
    caps["standalone_counter"] = true;
    caps["standalone_page_program"] = true;
    caps["standalone_interactive_program"] = true;
    caps["program_clock"] = true;
    caps["network_clock"] = hardware_.clockAvailable();
    caps["restore_defaults"] = hardware_.userDataResetAvailable();
    caps["recovery_boot"] = hardware_.recoveryBootAvailable();
    caps["wifi_provisioning"] = hardware_.wifiAvailable();
    caps["wireless_bridge"] = hardware_.wirelessAvailable();
    caps["wireless_display"] = hardware_.wirelessAvailable();
    caps["wireless_unified"] = hardware_.wirelessAvailable();
    caps["wireless_runtime_role"] = hardware_.wirelessAvailable();
    caps["wireless_bidirectional"] = hardware_.wirelessAvailable();
    caps["wireless_events"] = hardware_.wirelessAvailable();
    auto panels = data["display_panels"].to<JsonArray>();
    for (const auto* panel : {"st7789_240x320", "st7789_240x240", "st7735s_128x160"}) panels.add(panel);
    auto builtin = data["builtin_led"].to<JsonObject>();
    builtin["type"] = "ws2812"; builtin["pin"] = kBuiltinRgbPin; builtin["max_component"] = 32;
    builtin["physical_verified"] = false;
    caps["sd"] = hardware_.sdAvailable(); caps["sd_probe"] = hardware_.sdAvailable(); caps["sd_files"] = hardware_.sdFilesAvailable();
    if (kUnifiedBoard) {
      caps["camera_config"] = true; caps["camera_sensor_config"] = true; caps["web_dashboard"] = true;
    }
    if (onboardCamera()) caps["sd_onboard"] = hardware_.sdAvailable();
    if (cameraEnabled()) {
      caps["camera"] = true;
      caps["camera_wifi"] = hardware_.wifiAvailable();
      caps["camera_web"] = true;
    }
    for (const auto* name : {"student_web", "ai"}) caps[name] = false;
    auto limits = data["limits"].to<JsonObject>();
    limits["line_bytes"] = kMaxLine; limits["servos"] = kMaxServos;
    limits["program_bytes"] = kMaxProgramBytes; limits["program_steps"] = 64;
    limits["program_pages"] = 8; limits["program_variables"] = 8;
    limits["pwm_channels"] = display_.enabled && display_.backlight >= 0 ? 3 : 4;
    limits["display_text_bytes"] = 192;
    limits["display_bitmap_pixels"] = 384;
    limits["audio_chunk_bytes"] = kAudioChunkBytes; limits["audio_stream_bytes"] = 1920000;
    limits["page_project_bytes"] = kMaxPageProjectBytes; limits["page_upload_chunk_bytes"] = 768;
    limits["page_count"] = 4; limits["page_widgets"] = 32; limits["page_images"] = 4; limits["page_image_edge"] = 48;
    limits["pwm_frequency_hz"] = kDefaultPwmHz;
    limits["pwm_min_hz"] = kMinPwmHz; limits["pwm_max_hz"] = kMaxPwmHz;
    limits["pwm_extra_frequencies"] = kExtraPwmFrequencies;
    limits["lease_ms"] = kLeaseMs; return;
  }
  if (op == "device.status") {
    data["reset_pending"] = reset_pending_;
    data["session_active"] = !session_.empty(); data["maintenance"] = maintenance_;
    data["storage_fault"] = storage_fault_; data["config_revision"] = revision_;
    writeAudioInfo(data["audio"].to<JsonObject>());
    writeSdInfo(data["sd"].to<JsonObject>());
    writeProgramInfo(data["program"].to<JsonObject>());
    auto led = data["led"].to<JsonObject>();
    led["red"] = led_[0]; led["green"] = led_[1]; led["blue"] = led_[2];
    led["driver_ok"] = led_driver_ok_; led["physical_verified"] = false;
    auto display = data["display"].to<JsonObject>();
    const auto effective_display = effectiveDisplaySpec();
    display["configured"] = effective_display.enabled; display["claimed"] = display_.enabled;
    display["saved_configured"] = saved_display_.enabled; display["active"] = display_active_;
    display["driver_ok"] = display_driver_ok_; display["panel"] = effective_display.enabled ? effective_display.panel : "";
    int width, height; displaySize(effective_display, width, height);
    display["width"] = width; display["height"] = height;
    display["rotation"] = effective_display.rotation;
    display["configured_rotation"] = saved_display_.enabled ? saved_display_.rotation : display_.rotation;
    display["brightness"] = display_.enabled ? display_brightness_ : (saved_display_.enabled ? saved_display_.brightness : 0);
    display["physical_verified"] = false;
    data["standalone_active"] = standalone_active_;
    writePagesInfo(data["pages"].to<JsonObject>());
    auto gpio = data["gpio"].to<JsonArray>();
    for (size_t pin = 0; pin < modes_.size(); ++pin) if (modes_[pin] != PinMode::Unset) {
      auto item = gpio.add<JsonObject>(); item["pin"] = pin;
      item["mode"] = modeName(modes_[pin]);
      if (modes_[pin] == PinMode::Pwm) {
        const auto& pwm = pwm_[pin];
        item["value"] = pwm.duty;
        item["requested_hz"] = pwm.requested_hz;
        item["frequency_hz"] = pwm.timing.frequency_hz;
        item["resolution_bits"] = pwm.timing.resolution_bits;
      } else {
        item["value"] = values_[pin];
      }
      if (output_guards_[pin].tripped) item["safe_latched"] = true;
      if (output_guards_[pin].fault) {
        item["output_fault"] = true;
        item["value"] = nullptr;
      }
    }
    auto servos = data["servos"].to<JsonArray>();
    for (size_t i = 0; i < servo_count_; ++i) {
      auto item = servos.add<JsonObject>(); item["name"] = servos_[i].name; item["pin"] = servos_[i].pin;
      item["active"] = servos_[i].active;
      if (servos_[i].angle >= 0) item["angle"] = servos_[i].angle; else item["angle"] = nullptr;
      item["position_verified"] = false;
    }
    return;
  }
  if (op == "pins.list") {
    const bool paged = !args["offset"].isNull() || !args["limit"].isNull();
    int offset = 0, limit = 45;
    if (paged) {
      if (!onlyKeys(args, {"offset", "limit"}) || !integer(args["offset"]) || !integer(args["limit"]) ||
          args["offset"].as<int>() < 0 || args["offset"].as<int>() > 45 ||
          args["limit"].as<int>() < 1 || args["limit"].as<int>() > 12)
        return fail(response, "INVALID_ARGUMENT", "Pin pages require offset0..45 and limit1..12");
      offset = args["offset"]; limit = args["limit"];
      data["offset"] = offset; data["total"] = 45;
      if (offset + limit < 45) data["next_offset"] = offset + limit;
      else data["next_offset"] = nullptr;
    } else if (!onlyKeys(args, {})) return fail(response, "INVALID_ARGUMENT", "Unknown pins.list arguments");
    auto pins = data["pins"].to<JsonArray>();
    int index = 0;
    for (int pin = 0; pin <= 48; ++pin) {
      if (!validPin(pin)) continue;
      if (index++ < offset) continue;
      if (index > offset + limit) break;
      auto item = pins.add<JsonObject>(); const bool reserved = pinReserved(pin);
      item["pin"] = pin; item["input"] = true; item["output"] = true;
      item["adc"] = pin >= 1 && pin <= 20; item["reserved"] = reserved;
      if (paged) {
        item["digital_input"] = true; item["digital_output"] = true;
        item["analog_input"] = pin >= 1 && pin <= 20;
        item["analog_output"] = false; item["pwm_output"] = true;
      }
      item["owner"] = pinOwner(pin);
    }
    return;
  }
  if (op == "config.get") {
    data["revision"] = revision_; writeSavedConfig(data["config"].to<JsonObject>());
    writeConfig(data["session_config"].to<JsonObject>()); return;
  }
  if (op == "wifi.status") return dispatchWifi(op, args, response, now_ms);
  if (op == "wireless.status" || op == "wireless.events") return dispatchWireless(op, args, response);
  if (op == "clock.status") return dispatchClock(op, args, response);
  if (op == "sd.status") return dispatchSd(op, args, response);
  if (op == "camera.web.status") return dispatchCamera(op, args, response);
  if (op == "camera.config.get") return dispatchCameraConfig(op, args, response);
  if (op == "camera.sensor.get") return dispatchCameraSensor(op, args, response);
  if (op == "camera.display.status") return dispatchCameraDisplay(op, args, response);
  if (op == "voice.assistant.status") return dispatchVoiceAssistant(op, args, response);
  if (op == "web.status" || op == "web.dashboard.get") return dispatchDashboard(op, args, response);
  if (op == "pages.info") return writePagesInfo(data);
  if (op == "audio.info") return writeAudioInfo(data);
  if (op == "program.info") return writeProgramInfo(data);
  if (reset_pending_ && op != "session.open" && op != "session.close" &&
      op != "session.heartbeat" && op != "device.restore_defaults")
    return fail(response, "DEVICE_RESTART_PENDING", "Reset is pending; query status or retry restore, then reconnect after restart");
  const auto sessionValue = request["session_id"];
  if (!text(sessionValue, 40)) {
    return fail(response, "SESSION_REQUIRED", "A session_id of 1 to 40 bytes is required");
  }
  const std::string session = sessionValue.as<std::string>();
  if (op == "session.open") {
    if (!session_.empty() && session_ != session) return fail(response, "DEVICE_BUSY", "Another session owns the device");
    const auto opened = hardware_.monotonicMs();
    if (session_.empty()) {
      if (!stopOutputs()) return fail(response, "HARDWARE_ERROR", "Output cleanup failed before taking control");
      clearSessionConfiguration();
    }
    session_ = session; last_seen_ms_ = now_ms + (hardware_.monotonicMs() - opened);
    motion_session_deadline_ms_.store(last_seen_ms_ + kLeaseMs);
    data["session_id"] = session_; data["lease_ms"] = kLeaseMs; return;
  }
  if (session_.empty() || session != session_) return fail(response, "SESSION_REQUIRED", "Session is missing, expired or not the owner");
  if (!internal_program_action_) {
    // Check before renewing so a delayed request cannot rescue an expired drive command.
    const auto guard_started = hardware_.monotonicMs();
    checkMotionTimeouts(now_ms);
    now_ms += hardware_.monotonicMs() - guard_started;
    const bool motion_op = op.compare(0, 6, "motor.") == 0 ||
        op.compare(0, 8, "stepper.") == 0 || op.compare(0, 4, "esc.") == 0;
    const bool expired_motion = motion_op && static_cast<int32_t>(now_ms - motion_session_deadline_ms_.load()) >= 0;
    if (expired_motion &&
        (op == "motor.setup" || op == "motor.write" || op == "motor.arm" ||
         op == "stepper.setup" || op == "stepper.move" || op == "esc.setup" || op == "esc.arm" || op == "esc.write"))
      return fail(response, "SESSION_REQUIRED", "Motion session expired before this request could be handled");
    last_seen_ms_ = now_ms;
    if (!expired_motion) motion_session_deadline_ms_.store(now_ms + kLeaseMs);
  }
  if (op == "session.heartbeat") { data["lease_ms"] = kLeaseMs; return; }
  if (op == "device.restore_defaults") return dispatchRestore(args, response);
  if (op == "sd.release") return dispatchSd(op, args, response);
  if (op == "camera.release" || op == "camera.wifi.stop") return dispatchCamera(op, args, response);
  if (op == "camera.web.set") return dispatchCamera(op, args, response);
  if (op == "camera.config.set") return dispatchCameraConfig(op, args, response);
  if (op == "camera.sensor.set") return dispatchCameraSensor(op, args, response);
  if ((op == "camera.display.live" || op == "camera.display.overlay") && !internal_program_action_)
    return dispatchLiveDisplay(op, args, response, now_ms);
  if (op == "camera.display.set" && !internal_program_action_) return dispatchCameraDisplay(op, args, response);
  if (op == "voice.assistant.configure" && !internal_program_action_) return dispatchVoiceAssistant(op, args, response);
  if (op == "web.configure" || op == "web.dashboard.set") return dispatchDashboard(op, args, response);
  if (op == "clock.configure" || op == "clock.sync") return dispatchClock(op, args, response);
  if (op == "wifi.connect" || op == "wifi.clear") return dispatchWifi(op, args, response, now_ms);
  if (op == "wireless.configure") return dispatchWireless(op, args, response);
  if (op == "wireless.role.set" || op == "wireless.apply" || op == "wireless.emit")
    return dispatchWireless(op, args, response);
  if (op == "wireless.indicator.configure") return dispatchWireless(op, args, response);
  if (op == "session.close") {
    const bool stopped = stopOutputs(true); session_.clear(); clearPageUpload(); clearAudioSession();
    program_previous_audio_ = AudioSpec{};
    if (!stopped) return fail(response, "HARDWARE_ERROR", "Session closed; output cleanup failed, check device.status");
    clearSessionConfiguration();
    if (!resumeDefaultPage()) return fail(response, "HARDWARE_ERROR", "Session closed; default page failed to resume");
    data["closed"] = true; return;
  }
  if (op == "outputs.stop") {
    if (!stopOutputs(true)) return fail(response, "HARDWARE_ERROR", "Output cleanup failed, check device.status");
    data["stopped"] = true; return;
  }
  if (op == "maintenance.enter") {
    maintenance_ = true;
    const bool stopped = stopOutputs();
    if (!hardware_.saveState(stateBlob(true, revision_, saved_servos_, saved_servo_count_, saved_display_))) {
      storage_fault_ = true;
      return fail(response, "STORAGE_ERROR", "Maintenance flag was not saved; do not rewire yet");
    }
    storage_fault_ = false;
    if (!stopped) return fail(response, "HARDWARE_ERROR", "Maintenance saved; output cleanup failed, check device.status");
    data["maintenance"] = true; return;
  }
  if (op == "config.apply") {
    if (!maintenance_) return fail(response, "MAINTENANCE_REQUIRED", "Enter maintenance before changing wiring");
    if (!args["expected_revision"].is<uint32_t>() || args["expected_revision"].is<bool>())
      return fail(response, "INVALID_ARGUMENT", "expected_revision must be an unsigned integer");
    if (args["expected_revision"].as<uint32_t>() != revision_)
      return fail(response, "CONFIG_REVISION_MISMATCH", "Read the latest configuration before applying changes");
    if (!args["config"].is<JsonObjectConst>()) return fail(response, "CONFIG_INVALID", "config must be an object");
    std::array<ServoSpec, kMaxServos> next{}; size_t count = 0; DisplaySpec next_display; std::string error;
    if (!parseConfig(args["config"].as<JsonObjectConst>(), next, count, next_display, error))
      return fail(response, error.compare(0, 17, "RESOURCE_CONFLICT") == 0 ? "RESOURCE_CONFLICT" : "CONFIG_INVALID", error.c_str());
    if (revision_ == std::numeric_limits<uint32_t>::max()) return fail(response, "CONFIG_INVALID", "Configuration revision exhausted");
    const auto revision = revision_ + 1;
    if (!stopOutputs()) return fail(response, "HARDWARE_ERROR", "Release old outputs before changing mappings");
    PageSettings next_pages = page_settings_;
    if (next_pages.startup_enabled && !pageFitsDisplay(page_project_, next_display)) next_pages.startup_enabled = false;
    if (!hardware_.saveState(stateBlob(true, revision, next, count, next_display, &next_pages))) {
      storage_fault_ = true;
      return fail(response, "STORAGE_ERROR", "Configuration was not saved; previous mapping is retained");
    }
    servos_ = next; servo_count_ = count; display_ = next_display; display_brightness_ = display_.brightness;
    saved_servos_ = next; saved_servo_count_ = count; saved_display_ = next_display;
    page_settings_ = next_pages;
    revision_ = revision; storage_fault_ = false;
    data["revision"] = revision_; writeConfig(data["config"].to<JsonObject>()); return;
  }
  if (op == "maintenance.exit") {
    if (storage_fault_) return fail(response, "STORAGE_ERROR", "Repair and save configuration before leaving maintenance");
    if (!hardware_.saveState(stateBlob(false, revision_, saved_servos_, saved_servo_count_, saved_display_)))
      return fail(response, "STORAGE_ERROR", "Maintenance flag could not be cleared");
    maintenance_ = false; applyWirelessIndicator(); data["maintenance"] = false; return;
  }
  if (!live_display_host_.empty() && (op.compare(0, 8, "program.") == 0 ||
      op.compare(0, 6, "pages.") == 0 || op.compare(0, 8, "display.") == 0))
    return fail(response, "RESOURCE_CONFLICT", "The live camera display owns the screen; call outputs.stop first");
  if (op.compare(0, 8, "program.") == 0) return dispatchProgram(op, args, response, now_ms);
  if (program_context_active_ && !internal_program_action_) {
    const bool shared_audio = program_running_ && program_interactive_ && !maintenance_ && !storage_fault_ &&
      (op == "audio.begin" || op == "audio.record.begin" || op == "audio.read" || op == "audio.record.end" ||
       op == "audio.play.begin" || op == "audio.write" || op == "audio.play.end" ||
       op == "audio.stop" || op == "audio.release");
    if (!shared_audio)
      return fail(response, "RESOURCE_CONFLICT", "Saved program owns outputs; call program.stop before live operations");
  }
  if (op == "display.configure" || op == "servo.configure" || op == "display.unconfigure")
    return dispatchPeripheralConfigure(op, args, response);
  if (op.compare(0, 6, "pages.") == 0) return dispatchPages(op, args, response);
  if (op.compare(0, 6, "audio.") == 0) return dispatchAudio(op, args, response);
  if (op == "display.release") return dispatchDisplay(op, args, response);
  if (dispatchMotion(op, args, response, now_ms) || dispatchPeripheral(op, args, response)) return;
  if (maintenance_) return fail(response, "MAINTENANCE_REQUIRED", "Hardware operations are disabled in maintenance");
  if (op.compare(0, 7, "camera.") == 0) return dispatchCamera(op, args, response);
  if (op == "ultrasonic.measure") return dispatchUltrasonic(args, response);
  if (op.compare(0, 3, "sd.") == 0) return dispatchSd(op, args, response);
  if (op == "wireless.request") return dispatchWireless(op, args, response);
  if (op.compare(0, 8, "display.") == 0) return dispatchDisplay(op, args, response);
  if (op == "led.set" || op == "led.off") {
    if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb)
      return fail(response, "RESOURCE_CONFLICT", "RGB is reserved by wireless indicator; disable it before LED operations");
    std::array<int, 3> next{};
    const char* colors[] = {"red", "green", "blue"};
    if (op == "led.set") for (size_t i = 0; i < 3; ++i) {
      if (!integer(args[colors[i]]) || args[colors[i]].as<int>() < 0 || args[colors[i]].as<int>() > 32)
        return fail(response, "INVALID_ARGUMENT", "RGB components must be integers from 0 to 32");
      next[i] = args[colors[i]].as<int>();
    }
    led_driver_ok_ = hardware_.writeLed(next[0], next[1], next[2]);
    if (!led_driver_ok_) return fail(response, "HARDWARE_ERROR", "RGB command failed; check LED status and reset board");
    led_ = next;
    data["red"] = led_[0]; data["green"] = led_[1]; data["blue"] = led_[2];
    data["state"] = "commanded"; data["physical_verified"] = false; return;
  }
  if (op == "servo.move" || op == "servo.release") {
    if (!args["device"].is<const char*>()) return fail(response, "INVALID_ARGUMENT", "device must be a servo name");
    auto* servo = findServo(args["device"].as<std::string>());
    const auto* definition = servo ? servo : (program_context_active_ ? nullptr : savedServo(args["device"].as<std::string>()));
    if (!definition) return fail(response, "DEVICE_NOT_FOUND", "Configure the servo first");
    if (op == "servo.release" && !servo) { data["released"] = true; return; }
    if (op == "servo.release") { hardware_.releasePin(servo->pin); servo->active = false; data["released"] = true; return; }
    if (!integer(args["angle"])) return fail(response, "INVALID_ARGUMENT", "angle must be an integer");
    const int angle = args["angle"].as<int>();
    if (angle < definition->min_angle || angle > definition->max_angle)
      return fail(response, "ANGLE_OUT_OF_RANGE", "Angle is outside calibrated limits");
    if (!servo) {
      std::string error;
      if (servo_count_ == kMaxServos || servoConflict(*definition, error))
        return fail(response, "RESOURCE_CONFLICT", error.empty() ? "At most four servos can be claimed" : error.c_str());
      servos_[servo_count_] = *definition; servo = &servos_[servo_count_++];
    }
    const int pulse = servo->min_pulse_us + ((servo->max_pulse_us - servo->min_pulse_us) * angle + 90) / 180;
    if (!hardware_.writeServo(servo->pin, pulse)) {
      hardware_.releasePin(servo->pin); servo->active = false;
      return fail(response, "HARDWARE_ERROR", "Servo PWM could not be written");
    }
    servo->active = true; servo->angle = angle;
    data["state"] = "commanded"; data["angle"] = angle; data["position_verified"] = false; return;
  }
  const bool pinOperation = op == "gpio.setup" || op == "gpio.read" || op == "gpio.write" ||
      op == "gpio.release" || op == "adc.read" || op == "adc.read_mv" || op == "pwm.write" ||
      op == "gpio.edges" || op == "gpio.pulse_in";
  if (!pinOperation) return fail(response, "UNSUPPORTED_OPERATION", "This firmware does not implement that operation");
  if (!integer(args["pin"])) return fail(response, "INVALID_ARGUMENT", "pin must be an integer");
  const int pin = args["pin"].as<int>();
  if (!validPin(pin)) return fail(response, "PIN_INVALID", "GPIO does not exist on ESP32-S3");
  if (pinReserved(pin)) return fail(response, "PIN_RESERVED", "GPIO is reserved by this board profile");
  if (wirelessIndicatorPin(pin)) return fail(response, "RESOURCE_CONFLICT", "GPIO is reserved by wireless indicator");
  if (servoForPin(pin) || displayPin(display_, pin) || audioPin(pin) || sdPin(pin) || peripheralForPin(pin)) {
    const auto message = "GPIO " + std::to_string(pin) + " is claimed by " + pinOwner(pin);
    return fail(response, "RESOURCE_CONFLICT", message.c_str());
  }
  if (op == "gpio.setup") {
    if (!args["mode"].is<const char*>()) return fail(response, "INVALID_ARGUMENT", "mode is required");
    const std::string mode = args["mode"].as<std::string>(); PinMode next = PinMode::Unset;
    if (mode == "input") next = PinMode::Input;
    else if (mode == "input_pullup") next = PinMode::InputPullup;
    else if (mode == "input_pulldown") next = PinMode::InputPulldown;
    else if (mode == "output") next = PinMode::Output;
    else if (mode == "output_open_drain") next = PinMode::OutputOpenDrain;
    else if (mode == "pwm") next = PinMode::Pwm;
    else return fail(response, "INVALID_ARGUMENT", "Unsupported GPIO mode");
    InputWatch watch;
    if (!args["debounce_ms"].isUnbound() || !args["edge"].isUnbound()) {
      if (next != PinMode::Input && next != PinMode::InputPullup && next != PinMode::InputPulldown)
        return fail(response, "INVALID_ARGUMENT", "debounce_ms and edge require a digital input");
      if (!args["debounce_ms"].isUnbound()) {
        if (!integer(args["debounce_ms"]) || args["debounce_ms"].as<int>() < 0 ||
            args["debounce_ms"].as<int>() > 1000)
          return fail(response, "INVALID_ARGUMENT", "debounce_ms must be an integer from 0 to 1000");
        watch.debounce_ms = args["debounce_ms"];
      }
      if (!args["edge"].isUnbound()) {
        if (args["edge"] == "rising") watch.edge_mask = 1;
        else if (args["edge"] == "falling") watch.edge_mask = 2;
        else if (args["edge"] == "both") watch.edge_mask = 3;
        else return fail(response, "INVALID_ARGUMENT", "edge must be rising, falling or both");
      }
    }
    OutputGuard guard;
    guard.safe_level = next == PinMode::OutputOpenDrain ? 1 : 0;
    if (!args["safe_level"].isUnbound()) {
      if (!integer(args["safe_level"]) || args["safe_level"].as<int>() < 0 || args["safe_level"].as<int>() > 1)
        return fail(response, "INVALID_ARGUMENT", "safe_level must be integer 0 or 1");
      guard.safe_level = args["safe_level"];
    }
    if (!args["timeout_ms"].isUnbound()) {
      if ((!digitalOutput(next) && next != PinMode::Pwm) || !args["timeout_ms"].is<uint32_t>() ||
          args["timeout_ms"].is<bool>() || args["timeout_ms"].as<uint32_t>() < kMinOutputTimeoutMs ||
          args["timeout_ms"].as<uint32_t>() > kLeaseMs)
        return fail(response, "INVALID_ARGUMENT", "timeout_ms requires output or PWM and a timeout of 50 to 6000 ms");
      guard.timeout_ms = args["timeout_ms"];
    } else if (!args["safe_level"].isUnbound()) {
      return fail(response, "INVALID_ARGUMENT", "safe_level requires timeout_ms");
    }
    int initial = guard.safe_level;
    if (!args["initial"].isUnbound()) {
      if (!digitalOutput(next) || !integer(args["initial"]) || args["initial"].as<int>() < 0 || args["initial"].as<int>() > 1)
        return fail(response, "INVALID_ARGUMENT", "initial must be integer 0 or 1 and requires digital output mode");
      initial = args["initial"].as<int>();
    }
    const bool custom_frequency = !args["frequency_hz"].isUnbound();
    int frequency_hz = kDefaultPwmHz;
    if (custom_frequency) {
      if (next != PinMode::Pwm || !integer(args["frequency_hz"]))
        return fail(response, "INVALID_ARGUMENT", "frequency_hz must be an integer and requires PWM mode");
      frequency_hz = args["frequency_hz"].as<int>();
      if (frequency_hz < kMinPwmHz || frequency_hz > kMaxPwmHz)
        return fail(response, "INVALID_ARGUMENT", "frequency_hz must be within 50 to 100000 Hz");
    }
    if (next == PinMode::Pwm) {
      size_t count = 0;
      for (size_t p = 0; p < pwm_.size(); ++p) if (p != static_cast<size_t>(pin) && pwm_[p].requested_hz) ++count;
      const size_t limit = display_.enabled && display_.backlight >= 0 ? 3 : 4;
      if (count >= limit) return fail(response, "RESOURCE_CONFLICT", "General PWM channels are exhausted; backlight reserves one channel");
      if (!pwmFrequencyAvailable(pin, frequency_hz))
        return fail(response, "RESOURCE_CONFLICT", "At most two PWM frequencies other than 50 and 1000 Hz can run together");
    }
    const auto setup_started = hardware_.monotonicMs();
    if (modes_[pin] != PinMode::Unset) releaseGpio(pin);
    if (next == PinMode::Pwm) {
      PwmTiming timing;
      if (!hardware_.configurePwm(pin, frequency_hz, timing) ||
          (guard.safe_level != 0 && !hardware_.writePwm(pin, 100, timing.resolution_bits))) {
        releaseGpio(pin);
        return fail(response, "HARDWARE_ERROR", "PWM could not be configured");
      }
      pwm_[pin] = {frequency_hz, timing, 100.0 * guard.safe_level};
      if (custom_frequency) {
        data["requested_hz"] = frequency_hz;
        data["frequency_hz"] = timing.frequency_hz;
        data["resolution_bits"] = timing.resolution_bits;
      }
    } else if (!hardware_.configurePin(pin, next, initial)) {
      releaseGpio(pin);
      return fail(response, "HARDWARE_ERROR", "GPIO could not be configured");
    }
    if (watch.active()) {
      const int level = hardware_.readDigital(pin);
      if (level != 0 && level != 1) {
        releaseGpio(pin);
        return fail(response, "HARDWARE_ERROR", "Could not read initial GPIO level");
      }
      watch.stable = watch.pending = level;
      watch.changed_ms = now_ms;
    }
    input_watches_[pin] = watch;
    if (guard.timeout_ms) {
      guard.updated_ms = now_ms + (hardware_.monotonicMs() - setup_started);
      data["timeout_ms"] = guard.timeout_ms;
      data["safe_level"] = guard.safe_level;
    }
    output_guards_[pin] = guard;
    modes_[pin] = next; values_[pin] = initial; data["pin"] = pin; data["mode"] = mode; return;
  }
  if (op == "gpio.release") {
    releaseGpio(pin);
    data["pin"] = pin; data["released"] = true; return;
  }
  if (modes_[pin] == PinMode::Unset) return fail(response, "INVALID_ARGUMENT", "Call gpio.setup first");
  if (op == "adc.read" || op == "adc.read_mv") return readAdc(pin, args, op == "adc.read_mv", response);
  if (op == "gpio.edges") return readGpioEdges(pin, args, response);
  if (op == "gpio.pulse_in") return measureGpioPulse(pin, args, response);
  if (op == "gpio.read") {
    if (output_guards_[pin].fault) return fail(response, "HARDWARE_ERROR", "Safe output could not be driven");
    if (modes_[pin] == PinMode::Pwm) return fail(response, "INVALID_ARGUMENT", "Read PWM duty from device.status");
    const bool commanded = digitalOutput(modes_[pin]);
    const int value = commanded ? values_[pin] :
        (input_watches_[pin].active() ?
          (sampleGpioInput(pin, now_ms) ? input_watches_[pin].stable : -1) : hardware_.readDigital(pin));
    if (value != 0 && value != 1) return fail(response, "HARDWARE_ERROR", "Digital input read failed");
    data["pin"] = pin; data["value"] = value; data["source"] = commanded ? "commanded" : "input"; return;
  }
  if (op == "gpio.write") {
    if (!digitalOutput(modes_[pin])) return fail(response, "INVALID_ARGUMENT", "GPIO is not configured as digital output");
    auto& guard = output_guards_[pin];
    if (guard.tripped) return fail(response, "OUTPUT_GUARD_LATCHED", "Call gpio.setup to re-arm the output");
    if (!integer(args["value"]) || args["value"].as<int>() < 0 || args["value"].as<int>() > 1)
      return fail(response, "INVALID_ARGUMENT", "value must be integer 0 or 1");
    const int value = args["value"].as<int>();
    const auto write_started = hardware_.monotonicMs();
    if (!hardware_.writeDigital(pin, value)) {
      if (guard.timeout_ms) tripOutputGuard(pin);
      else releaseGpio(pin);
      return fail(response, "HARDWARE_ERROR", "Digital output failed");
    }
    if (guard.timeout_ms) guard.updated_ms = now_ms + (hardware_.monotonicMs() - write_started);
    values_[pin] = value; data["pin"] = pin; data["value"] = value; return;
  }
  writePwm(pin, args, response, now_ms);
}

void DeviceCore::releaseGpio(int pin) {
  hardware_.releasePin(pin);
  modes_[pin] = PinMode::Unset;
  values_[pin] = 0;
  pwm_[pin] = {};
  output_guards_[pin] = {};
  input_watches_[pin] = {};
}

void DeviceCore::checkOutputGuards(uint32_t now_ms) {
  for (size_t pin = 0; pin < output_guards_.size(); ++pin) {
    const auto& guard = output_guards_[pin];
    if (guard.timeout_ms && !guard.tripped && now_ms - guard.updated_ms >= guard.timeout_ms)
      tripOutputGuard(static_cast<int>(pin));
  }
}

bool DeviceCore::tripOutputGuard(int pin) {
  auto& guard = output_guards_[pin];
  if (guard.tripped) return !guard.fault;
  guard.tripped = true;
  bool ok;
  if (modes_[pin] == PinMode::Pwm) {
    auto& pwm = pwm_[pin];
    const double duty = 100.0 * guard.safe_level;
    ok = hardware_.writePwm(pin, duty, pwm.timing.resolution_bits);
    if (ok) pwm.duty = duty;
  } else {
    ok = hardware_.writeDigital(pin, guard.safe_level);
    if (ok) values_[pin] = guard.safe_level;
  }
  if (!ok) hardware_.releasePin(pin);
  guard.fault = !ok;
  return ok;
}

bool DeviceCore::sampleGpioInput(int pin, uint32_t now_ms) {
  auto& watch = input_watches_[pin];
  const int level = hardware_.readDigital(pin);
  if (level != 0 && level != 1) {
    watch.pending = watch.stable;
    return false;
  }
  if (level != watch.pending) {
    watch.pending = level;
    watch.changed_ms = now_ms;
  }
  if (level == watch.stable || now_ms - watch.changed_ms < watch.debounce_ms) return true;
  watch.stable = level;
  if (!(watch.edge_mask & (level ? 1 : 2))) return true;
  if (watch.length == kGpioEdgeCapacity) {
    watch.head = (watch.head + 1) % kGpioEdgeCapacity;
    --watch.length;
    if (watch.dropped < std::numeric_limits<uint32_t>::max()) ++watch.dropped;
  }
  const auto slot = (watch.head + watch.length) % kGpioEdgeCapacity;
  watch.edges[slot] = {now_ms, level};
  ++watch.length;
  return true;
}

void DeviceCore::readGpioEdges(int pin, JsonObjectConst args, JsonDocument& response) {
  auto& watch = input_watches_[pin];
  int limit = kGpioEdgeCapacity;
  if (!onlyKeys(args, {"pin", "limit"}))
    return fail(response, "INVALID_ARGUMENT", "Expected pin and optional limit");
  if (!args["limit"].isUnbound()) {
    if (!integer(args["limit"]) || args["limit"].as<int>() < 1 ||
        args["limit"].as<int>() > static_cast<int>(kGpioEdgeCapacity))
      return fail(response, "INVALID_ARGUMENT", "limit must be an integer from 1 to 8");
    limit = args["limit"];
  }
  if (!watch.edge_mask) return fail(response, "INVALID_ARGUMENT", "Configure edge detection first");
  auto data = response["data"].as<JsonObject>();
  auto events = data["events"].to<JsonArray>();
  const int count = std::min<int>(watch.length, limit);
  for (int i = 0; i < count; ++i) {
    const auto& edge = watch.edges[watch.head];
    auto event = events.add<JsonObject>();
    event["edge"] = edge.level ? "rising" : "falling";
    event["level"] = edge.level; event["time_ms"] = edge.time_ms;
    watch.head = (watch.head + 1) % kGpioEdgeCapacity;
  }
  watch.length -= count;
  data["pin"] = pin; data["dropped"] = watch.dropped;
}

void DeviceCore::measureGpioPulse(int pin, JsonObjectConst args, JsonDocument& response) {
  if (!onlyKeys(args, {"pin", "level", "timeout_us"}) || !integer(args["level"]) || !integer(args["timeout_us"]))
    return fail(response, "INVALID_ARGUMENT", "Expected integer level and timeout_us");
  const int level = args["level"], timeout_us = args["timeout_us"];
  if ((level != 0 && level != 1) || timeout_us < 100 || timeout_us > 30000)
    return fail(response, "INVALID_ARGUMENT", "level must be 0 or 1 and timeout_us within 100 to 30000");
  const auto mode = modes_[pin];
  if (mode != PinMode::Input && mode != PinMode::InputPullup && mode != PinMode::InputPulldown)
    return fail(response, "INVALID_ARGUMENT", "Pulse measurement requires a digital input");
  const int pulse = hardware_.measurePulse(pin, level, timeout_us);
  if (pulse < 0 || pulse > timeout_us) return fail(response, "HARDWARE_ERROR", "Pulse measurement failed");
  auto data = response["data"].as<JsonObject>();
  data["pin"] = pin; data["pulse_us"] = pulse;
}

void DeviceCore::readAdc(int pin, JsonObjectConst args, bool millivolts, JsonDocument& response) {
  if (!adcPin(pin)) return fail(response, "PIN_CAPABILITY_MISMATCH", "GPIO has no usable ADC channel");
  if (modes_[pin] != PinMode::Input || input_watches_[pin].active())
    return fail(response, "INVALID_ARGUMENT", "ADC requires plain input without pulls, debounce or edge tracking");
  auto data = response["data"].as<JsonObject>();
  if (!millivolts && args.size() == 1) {
    const int value = hardware_.readAdc(pin);
    if (value < 0 || value > 4095) return fail(response, "HARDWARE_ERROR", "ADC reading failed");
    data["pin"] = pin; data["raw"] = value; data["bits"] = 12;
    return;
  }
  if (!onlyKeys(args, {"pin", "samples", "filter", "attenuation_db"}))
    return fail(response, "INVALID_ARGUMENT", "Unknown ADC argument");
  int count = 1;
  bool median = false;
  AdcAttenuation attenuation = AdcAttenuation::Db12;
  if (!args["samples"].isUnbound()) {
    if (!integer(args["samples"]) || args["samples"].as<int>() < 1 ||
        args["samples"].as<int>() > static_cast<int>(kMaxAdcSamples))
      return fail(response, "INVALID_ARGUMENT", "samples must be an integer from 1 to 64");
    count = args["samples"];
  }
  if (!args["filter"].isUnbound()) {
    if (args["filter"] == "median") median = true;
    else if (args["filter"] != "mean") return fail(response, "INVALID_ARGUMENT", "filter must be mean or median");
  }
  if (!args["attenuation_db"].isUnbound()) {
    const auto attenuation_arg = args["attenuation_db"];
    if (!attenuation_arg.is<double>() || attenuation_arg.is<bool>())
      return fail(response, "INVALID_ARGUMENT", "attenuation_db must be a number");
    const double db = attenuation_arg.as<double>();
    if (db == 0) attenuation = AdcAttenuation::Db0;
    else if (db == 2.5) attenuation = AdcAttenuation::Db2_5;
    else if (db == 6) attenuation = AdcAttenuation::Db6;
    else if (db != 12) return fail(response, "INVALID_ARGUMENT", "attenuation_db must be 0, 2.5, 6 or 12");
  }
  std::array<int, kMaxAdcSamples> readings{};
  const auto status = hardware_.readAdcSamples(pin, attenuation, millivolts, readings.data(), count);
  if (status == AdcResult::CalibrationUnavailable)
    return fail(response, "ADC_CALIBRATION_UNAVAILABLE", "This channel has no usable eFuse ADC calibration");
  if (status != AdcResult::Ok) return fail(response, "HARDWARE_ERROR", "ADC sampling failed");
  int sum = 0;
  for (int i = 0; i < count; ++i) {
    if (readings[i] < 0 || readings[i] > (millivolts ? 5000 : 4095))
      return fail(response, "HARDWARE_ERROR", "Invalid ADC sample");
    sum += readings[i];
  }
  int value = (sum + count / 2) / count;
  if (median) {
    std::sort(readings.begin(), readings.begin() + count);
    value = (readings[(count - 1) / 2] + readings[count / 2] + 1) / 2;
  }
  data["pin"] = pin; data["samples"] = count;
  if (millivolts) {
    data["mv"] = value; data["calibrated"] = true;
  } else {
    data["raw"] = value; data["bits"] = 12;
  }
}

bool DeviceCore::pwmFrequencyAvailable(int pin, int frequency_hz) const {
  if (reservedPwmFrequency(frequency_hz)) return true;
  std::array<int, kExtraPwmFrequencies> others{};
  size_t count = 0;
  for (size_t p = 0; p < pwm_.size(); ++p) {
    if (p == static_cast<size_t>(pin) || pwm_[p].requested_hz == 0) continue;
    const int hz = pwm_[p].requested_hz;
    if (hz == frequency_hz || reservedPwmFrequency(hz) ||
        std::find(others.begin(), others.end(), hz) != others.end()) continue;
    others[count++] = hz;
    if (count == others.size()) return false;
  }
  return true;
}

void DeviceCore::writePwm(int pin, JsonObjectConst args, JsonDocument& response, uint32_t now_ms) {
  if (modes_[pin] != PinMode::Pwm) return fail(response, "INVALID_ARGUMENT", "GPIO is not configured as PWM");
  auto& guard = output_guards_[pin];
  if (guard.tripped) return fail(response, "OUTPUT_GUARD_LATCHED", "Call gpio.setup to re-arm the output");
  auto& pwm = pwm_[pin];
  auto data = response["data"].as<JsonObject>();
  const bool by_pulse = !args["pulse_us"].isUnbound();
  double duty;
  if (by_pulse) {
    if (!args["duty"].isUnbound() || !integer(args["pulse_us"]))
      return fail(response, "INVALID_ARGUMENT", "pulse_us must be an integer and replaces duty");
    const int pulse_us = args["pulse_us"].as<int>();
    const int64_t pulse_fraction = static_cast<int64_t>(pulse_us) * pwm.timing.frequency_hz;
    if (pulse_us < 0 || pulse_us > 20000 || pulse_fraction > 1000000)
      return fail(response, "INVALID_ARGUMENT", "pulse_us must fit within one PWM period");
    duty = pulse_fraction / 10000.0;
    data["pulse_us"] = pulse_us;
  } else {
    duty = args["duty"].as<double>();
    if (!args["duty"].is<double>() || !std::isfinite(duty) || duty < 0 || duty > 100)
      return fail(response, "INVALID_ARGUMENT", "duty must be a number from 0 to 100");
  }
  const auto write_started = hardware_.monotonicMs();
  if (!hardware_.writePwm(pin, duty, pwm.timing.resolution_bits)) {
    if (guard.timeout_ms) tripOutputGuard(pin);
    else releaseGpio(pin);
    return fail(response, "HARDWARE_ERROR", "PWM output failed");
  }
  pwm.duty = duty;
  if (guard.timeout_ms) guard.updated_ms = now_ms + (hardware_.monotonicMs() - write_started);
  data["pin"] = pin; data["duty"] = duty; data["frequency_hz"] = pwm.timing.frequency_hz;
}
DisplaySpec DeviceCore::effectiveDisplaySpec() const {
  auto spec = display_.enabled ? display_ : saved_display_;
  if (display_rotation_override_ >= 0) spec.rotation = display_rotation_override_;
  return spec;
}

void DeviceCore::dispatchUltrasonic(JsonObjectConst args, JsonDocument& response) {
  if (!onlyKeys(args, {"trigger_pin", "echo_pin", "timeout_us"}) || !integer(args["trigger_pin"]) ||
      !integer(args["echo_pin"]) || !integer(args["timeout_us"]))
    return fail(response, "INVALID_ARGUMENT", "trigger_pin, echo_pin and timeout_us must be integers");
  const int trigger_pin = args["trigger_pin"].as<int>();
  const int echo_pin = args["echo_pin"].as<int>();
  const int timeout_us = args["timeout_us"].as<int>();
  if (trigger_pin == echo_pin || timeout_us < 1000 || timeout_us > 30000)
    return fail(response, "INVALID_ARGUMENT", "Use distinct GPIOs and timeout_us from 1000 to 30000");
  for (int pin : {trigger_pin, echo_pin}) {
    if (!validPin(pin)) return fail(response, "PIN_INVALID", "GPIO does not exist on ESP32-S3");
    if (pinReserved(pin)) return fail(response, "PIN_RESERVED", "GPIO is reserved by this board profile");
    const auto owner = pinOwner(pin);
    if (!owner.empty()) {
      const auto message = "GPIO " + std::to_string(pin) + " is claimed by " + owner;
      return fail(response, "RESOURCE_CONFLICT", message.c_str());
    }
  }

  // The serialized dispatcher holds both otherwise idle pins only for this request.
  int echo_us = -1;
  if (hardware_.configurePin(echo_pin, PinMode::InputPulldown) && hardware_.configurePin(trigger_pin, PinMode::Output))
    echo_us = hardware_.measureEcho(trigger_pin, echo_pin, timeout_us);
  hardware_.releasePin(trigger_pin);
  hardware_.releasePin(echo_pin);
  if (echo_us < 0 || echo_us > timeout_us)
    return fail(response, "HARDWARE_ERROR", "Ultrasonic GPIO or pulse capture failed");
  response["data"]["echo_us"] = echo_us;
}

void DeviceCore::dispatchDisplay(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  auto data = response["data"].as<JsonObject>();
  const auto commanded = [&]() { data["state"] = "commanded"; data["physical_verified"] = false; };
  if (op == "display.begin" && !onlyKeys(args, {}))
    return fail(response, "INVALID_ARGUMENT", "display.begin takes no arguments");
  if (op == "display.release") {
    if (!onlyKeys(args, {})) return fail(response, "INVALID_ARGUMENT", "display.release takes no arguments");
    bool released = true;
    if (display_active_ || !display_driver_ok_) released = hardware_.releaseDisplay();
    display_driver_ok_ = released;
    if (!released) return fail(response, "HARDWARE_ERROR", "Display cleanup failed");
    display_active_ = false; display_rotation_override_ = -1; data["released"] = true; return;
  }
  if (!display_.enabled) {
    if (op != "display.begin" || program_context_active_ || !saved_display_.enabled)
      return fail(response, "DEVICE_NOT_FOUND", "Configure display first");
    std::string error;
    if (!claimSavedDisplay(error)) return fail(response, "RESOURCE_CONFLICT", error.c_str());
  }
  if (op == "display.begin") {
    if (!onlyKeys(args, {})) return fail(response, "INVALID_ARGUMENT", "display.begin takes no arguments");
    if (display_active_ || !display_driver_ok_) {
      if (!hardware_.releaseDisplay()) {
        display_driver_ok_ = false;
        return fail(response, "HARDWARE_ERROR", "Display cleanup failed before initialization");
      }
    }
    display_active_ = false; display_rotation_override_ = -1;
    display_driver_ok_ = hardware_.beginDisplay(display_);
    if (!display_driver_ok_) {
      hardware_.releaseDisplay();
      return fail(response, "HARDWARE_ERROR", "Display driver initialization failed");
    }
    display_active_ = true; display_brightness_ = display_.brightness;
    int width, height; displaySize(display_, width, height);
    data["width"] = width; data["height"] = height; data["panel"] = display_.panel;
    commanded(); return;
  }
  if (!display_active_) return fail(response, "INVALID_ARGUMENT", "Call display.begin first");
  if (!display_driver_ok_) return fail(response, "HARDWARE_ERROR", "Release and reinitialize display after driver failure");
  if (op == "display.rotation") {
    if (!onlyKeys(args, {"rotation"}) || !integer(args["rotation"]) ||
        args["rotation"].as<int>() < 0 || args["rotation"].as<int>() > 3)
      return fail(response, "INVALID_ARGUMENT", "rotation must be an integer from 0 to 3");
    const int rotation = args["rotation"];
    display_driver_ok_ = hardware_.rotationDisplay(rotation);
    if (!display_driver_ok_) return fail(response, "HARDWARE_ERROR", "Display rotation failed");
    display_rotation_override_ = rotation;
    standalone_active_ = false; shown_page_.clear(); page_text_overrides_.clear();
    int width, height; displaySize(effectiveDisplaySpec(), width, height);
    data["rotation"] = rotation; data["width"] = width; data["height"] = height; data["cleared"] = true;
    commanded(); return;
  }
  int width, height; displaySize(effectiveDisplaySpec(), width, height);
  if (op == "display.benchmark_spi") {
    if (!kUnifiedBoard) return fail(response, "UNSUPPORTED_CAPABILITY", "Display SPI benchmark needs the unified firmware");
    if (program_context_active_)
      return fail(response, "RESOURCE_CONFLICT", "Stop the Program before benchmarking the display");
    if (!onlyKeys(args, {"spi_hz"}) || !args["spi_hz"].is<uint32_t>() || args["spi_hz"].is<bool>())
      return fail(response, "INVALID_ARGUMENT", "spi_hz must be a supported integer clock in Hz");
    const auto spi_hz = args["spi_hz"].as<uint32_t>();
    if (!supportedTftSpiHz(spi_hz, display_.panel))
      return fail(response, "INVALID_ARGUMENT", "This display does not support the requested SPI clock");
    DisplaySpiBenchmark result;
    if (!hardware_.benchmarkDisplaySpi(spi_hz, result))
      return fail(response, "HARDWARE_ERROR", "Could not write the display benchmark frames");
    data["width"] = width; data["height"] = height; data["spi_hz"] = spi_hz;
    data["frames"] = result.frames; data["write_us"] = result.write_us;
    if (result.actual_spi_hz) data["actual_spi_hz"] = result.actual_spi_hz;
    commanded(); return;
  }
  const auto coordinate = [&](const char* name, int bound) {
    return integer(args[name]) && args[name].as<int>() >= 0 && args[name].as<int>() < bound;
  };
  const auto color = [&]() { return integer(args["color"]) && args["color"].as<int>() >= 0 && args["color"].as<int>() <= 65535; };
  bool success = false;
  if (op == "display.fill") {
    if (!onlyKeys(args, {"color"}) || !color()) return fail(response, "INVALID_ARGUMENT", "color must be RGB565 integer 0 to 65535");
    success = hardware_.fillDisplay(args["color"].as<uint16_t>());
  } else if (op == "display.text") {
    if (!onlyKeys(args, {"x", "y", "text", "color"}) || !color() || !coordinate("x", width) || !coordinate("y", height) ||
        !text(args["text"], 192) || !validDisplayText(args["text"].as<std::string>()))
      return fail(response, "INVALID_ARGUMENT", "Text requires screen coordinates and 1 to 192 valid UTF8 bytes without controls except newline");
    success = hardware_.textDisplay(args["x"], args["y"], args["text"].as<std::string>(), args["color"].as<uint16_t>());
  } else if (op == "display.rect") {
    if (!onlyKeys(args, {"x", "y", "width", "height", "color", "filled"}) || !color() ||
        !coordinate("x", width) || !coordinate("y", height) || !integer(args["width"]) || !integer(args["height"]) ||
        !args["filled"].is<bool>() || args["width"].as<int>() <= 0 || args["height"].as<int>() <= 0 ||
        args["width"].as<int>() > width - args["x"].as<int>() || args["height"].as<int>() > height - args["y"].as<int>())
      return fail(response, "INVALID_ARGUMENT", "Rectangle must fit the visible screen");
    success = hardware_.rectDisplay(args["x"], args["y"], args["width"], args["height"], args["color"].as<uint16_t>(), args["filled"]);
  } else if (op == "display.line") {
    if (!onlyKeys(args, {"x0", "y0", "x1", "y1", "color"}) || !color() ||
        !coordinate("x0", width) || !coordinate("x1", width) || !coordinate("y0", height) || !coordinate("y1", height))
      return fail(response, "INVALID_ARGUMENT", "Line endpoints must be on screen");
    success = hardware_.lineDisplay(args["x0"], args["y0"], args["x1"], args["y1"], args["color"].as<uint16_t>());
  } else if (op == "display.bitmap") {
    if (!onlyKeys(args, {"x", "y", "width", "height", "data"}) ||
        !coordinate("x", width) || !coordinate("y", height) || !integer(args["width"]) || !integer(args["height"]) ||
        args["width"].as<int>() <= 0 || args["height"].as<int>() <= 0 ||
        args["width"].as<int>() > width - args["x"].as<int>() || args["height"].as<int>() > height - args["y"].as<int>() ||
        !text(args["data"], 1024)) return fail(response, "INVALID_ARGUMENT", "Bitmap rectangle must fit the display");
    const size_t pixels = args["width"].as<size_t>() * args["height"].as<size_t>();
    std::string decoded;
    if (pixels > 384 || !decodePageBase64(args["data"].as<std::string>(), decoded, 768) || decoded.size() != pixels * 2)
      return fail(response, "INVALID_ARGUMENT", "Bitmap needs at most 384 RGB565 big-endian pixels");
    std::vector<uint16_t> colors(pixels);
    for (size_t i = 0; i < pixels; ++i)
      colors[i] = (static_cast<uint8_t>(decoded[2 * i]) << 8) | static_cast<uint8_t>(decoded[2 * i + 1]);
    success = hardware_.bitmapDisplay(args["x"], args["y"], args["width"], args["height"], colors.data());
  } else if (op == "display.brightness") {
    if (!onlyKeys(args, {"percent"}) || !integer(args["percent"]) || args["percent"].as<int>() < 0 || args["percent"].as<int>() > 100)
      return fail(response, "INVALID_ARGUMENT", "Brightness must be an integer from 0 to 100");
    if (display_.backlight < 0) return fail(response, "UNSUPPORTED_OPERATION", "This display has no GPIO-controlled backlight");
    success = hardware_.brightnessDisplay(args["percent"]);
    if (success) { display_brightness_ = args["percent"]; data["brightness"] = display_brightness_; }
  } else return fail(response, "UNSUPPORTED_OPERATION", "Unknown display operation");
  display_driver_ok_ = success;
  if (!success) return fail(response, "HARDWARE_ERROR", "Display command failed");
  commanded();
}
}  // namespace ai_maker
