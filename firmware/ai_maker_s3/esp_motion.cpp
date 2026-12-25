#include "esp_hardware.h"
#include <driver/gpio.h>
#include <driver/ledc.h>
#include <esp32-hal-periman.h>
#include <esp_rom_gpio.h>
#include <soc/gpio_sig_map.h>

namespace ai_maker {

void EspHardware::beginMotionWatchdog(DeviceCore& core) {
  esp_timer_create_args_t timer{};
  timer.callback = [](void* context) {
    static_cast<DeviceCore*>(context)->checkMotionTimeouts(millis(), true);
  };
  timer.arg = &core;
  timer.dispatch_method = ESP_TIMER_TASK;
  timer.name = "motion_guard";
  timer.skip_unhandled_events = true;
  if (esp_timer_create(&timer, &motion_watchdog_) != ESP_OK) return;
  if (esp_timer_start_periodic(motion_watchdog_, 5000) != ESP_OK) {
    esp_timer_delete(motion_watchdog_);
    motion_watchdog_ = nullptr;
  }
}

bool EspHardware::configureMotionPwm(int pin, int frequency_hz, PwmTiming& timing) {
  const auto gpio = static_cast<gpio_num_t>(pin);
  if (!configurePin(pin, PinMode::Output, 0) || gpio_hold_en(gpio) != ESP_OK) return false;
  motion_pin_held_[pin] = true;
  // Arduino's attach may inherit the previous duty of a reused LEDC channel.
  // Keep the physical pin low until the zero duty has reached the new timer.
  bool ready = configurePwm(pin, frequency_hz, timing);
  if (ready) {
    delay((1000 + timing.frequency_hz - 1) / timing.frequency_hz + 1);
    const int channel = perimanGetPinBusNum(pin);
    ready = channel >= 0 && channel < SOC_LEDC_CHANNEL_NUM &&
        ledc_get_duty(LEDC_LOW_SPEED_MODE, static_cast<ledc_channel_t>(channel)) == 0;
  }
  if (!ready && !cutMotionPwm(pin)) return false;
  if (gpio_hold_dis(gpio) != ESP_OK) return false;
  motion_pin_held_[pin] = false;
  return ready;
}

bool EspHardware::releaseMotionPin(int pin) {
  if (!Hardware::releaseMotionPin(pin)) return false;
  if (motion_pin_held_[pin] && gpio_hold_dis(static_cast<gpio_num_t>(pin)) != ESP_OK) return false;
  motion_pin_held_[pin] = false;
  return true;
}

bool EspHardware::cutMotionPwm(int pin) {
  const auto gpio = static_cast<gpio_num_t>(pin);
  if (gpio_set_level(gpio, 0) != ESP_OK) return false;
  esp_rom_gpio_connect_out_signal(pin, SIG_GPIO_OUT_IDX, false, false);
  // Leave LEDC bookkeeping for foreground release after the signal is safe.
  return gpio_set_direction(gpio, GPIO_MODE_OUTPUT) == ESP_OK;
}

bool EspHardware::startStepper(const StepperSpec& spec) {
  return configurePin(spec.enable_pin, PinMode::Output, spec.enable_active_low) &&
         configurePin(spec.step_pin, PinMode::Output, 0) &&
         configurePin(spec.dir_pin, PinMode::Output, 0) && stepper_.begin(spec);
}

}  // namespace ai_maker
