#include "board_stepper.h"

#include <algorithm>
#include <cmath>
#include <driver/gpio.h>
#include <esp_rom_sys.h>

namespace ai_maker {
namespace {

constexpr uint32_t kStepHighUs = 5;
constexpr double kMicrosPerSecond = 1000000;

bool writePin(int pin, bool high) {
  return gpio_set_level(static_cast<gpio_num_t>(pin), high) == ESP_OK;
}

uint64_t stepIntervalUs(int emitted, int total, int max_speed, int acceleration) {
  const double ramp_steps = std::min(total / 2.0, max_speed * max_speed / (2.0 * acceleration));
  const double ramp_time = std::sqrt(2.0 * ramp_steps / acceleration);
  const double peak_speed = ramp_time * acceleration;
  const double move_time = 2.0 * ramp_time + (total - 2.0 * ramp_steps) / peak_speed;
  const auto timeAt = [&](int position) {
    if (position <= ramp_steps) return std::sqrt(2.0 * position / acceleration);
    if (total - position <= ramp_steps)
      return move_time - std::sqrt(2.0 * (total - position) / acceleration);
    return ramp_time + (position - ramp_steps) / peak_speed;
  };
  const double interval = (timeAt(emitted + 1) - timeAt(emitted)) * kMicrosPerSecond;
  return static_cast<uint64_t>(std::ceil(std::max(interval, kMicrosPerSecond / max_speed)));
}

}  // namespace

bool BoardStepper::begin(const StepperSpec& spec) {
  const std::lock_guard<std::mutex> lock(mutex_);
  if (spec_.enable_pin >= 0 || !GPIO_IS_VALID_OUTPUT_GPIO(spec.step_pin) || !GPIO_IS_VALID_OUTPUT_GPIO(spec.dir_pin) ||
      !GPIO_IS_VALID_OUTPUT_GPIO(spec.enable_pin) || spec.step_pin == spec.dir_pin ||
      spec.step_pin == spec.enable_pin || spec.dir_pin == spec.enable_pin ||
      spec.max_speed < 20 || spec.max_speed > 2000 ||
      spec.acceleration < 10 || spec.acceleration > 10000) return false;
  spec_ = spec;
  status_ = {StepperPhase::Fault, 0, 0};
  if (!idlePins()) return false;

  esp_timer_create_args_t timer_args{};
  timer_args.callback = &BoardStepper::onAlarm;
  timer_args.arg = this;
  timer_args.dispatch_method = ESP_TIMER_TASK;
  timer_args.name = "stepper";
  if (esp_timer_create(&timer_args, &timer_) != ESP_OK) return false;
  status_ = {};
  return true;
}

bool BoardStepper::move(int steps) {
  const std::lock_guard<std::mutex> lock(mutex_);
  if (!timer_ || status_.phase == StepperPhase::Moving || status_.phase == StepperPhase::Fault ||
      steps == 0 || steps < -200000 || steps > 200000) return false;

  status_ = {StepperPhase::Moving, steps, 0};
  if (!writePin(spec_.dir_pin, steps > 0) ||
      !writePin(spec_.enable_pin, !spec_.enable_active_low) || !scheduleNextAlarm()) {
    failMove();
    return false;
  }
  return true;
}

bool BoardStepper::scheduleNextAlarm() {
  const int total = std::abs(status_.requested_steps);
  // Keep the driver enabled for the last planned interval after the final pulse.
  const int previous_step = std::min(std::abs(status_.emitted_steps), total - 1);
  const auto delay_us = stepIntervalUs(previous_step, total, spec_.max_speed, spec_.acceleration);
  // Schedule after the last actual pulse to avoid catch-up bursts after a slow callback.
  scheduled_us_ = esp_timer_get_time() + static_cast<int64_t>(delay_us);
  return esp_timer_start_once(timer_, delay_us) == ESP_OK;
}

void BoardStepper::onAlarm(void* context) {
  static_cast<BoardStepper*>(context)->handleAlarm();
}

void BoardStepper::handleAlarm() {
  const std::lock_guard<std::mutex> lock(mutex_);
  // IDF removes a one-shot from its list before dispatch. An alarm dequeued before
  // a stop or reconfiguration must leave the newly armed timer to its own callback.
  if (!timer_ || status_.phase != StepperPhase::Moving || esp_timer_is_active(timer_) ||
      esp_timer_get_time() < scheduled_us_) return;
  if (status_.emitted_steps == status_.requested_steps) {
    status_.phase = idlePins() ? StepperPhase::Completed : StepperPhase::Fault;
    return;
  }
  if (!writePin(spec_.step_pin, true)) {
    failMove();
    return;
  }
  status_.emitted_steps += status_.requested_steps > 0 ? 1 : -1;
  esp_rom_delay_us(kStepHighUs);
  if (!writePin(spec_.step_pin, false) || !scheduleNextAlarm()) {
    failMove();
  }
}

bool BoardStepper::idlePins() {
  const bool enable_inactive = writePin(spec_.enable_pin, spec_.enable_active_low);
  const bool step_low = writePin(spec_.step_pin, false);
  return enable_inactive && step_low;
}

bool BoardStepper::stopLocked() {
  if (spec_.enable_pin < 0) return true;
  const auto error = timer_ ? esp_timer_stop(timer_) : ESP_OK;
  const bool timer_stopped = error == ESP_OK || error == ESP_ERR_INVALID_STATE;
  const bool pins_idle = idlePins();
  if (!timer_stopped || !pins_idle) {
    status_.phase = StepperPhase::Fault;
    return false;
  }
  if (status_.phase == StepperPhase::Moving) status_.phase = StepperPhase::Stopped;
  return true;
}

void BoardStepper::failMove() {
  stopLocked();
  status_.phase = StepperPhase::Fault;
}

bool BoardStepper::stop() {
  const std::lock_guard<std::mutex> lock(mutex_);
  return stopLocked();
}

bool BoardStepper::end() {
  const std::lock_guard<std::mutex> lock(mutex_);
  if (!stopLocked()) return false;
  if (timer_ && esp_timer_delete(timer_) != ESP_OK) {
    status_.phase = StepperPhase::Fault;
    return false;
  }
  timer_ = nullptr;
  spec_ = {};
  status_ = {};
  return true;
}

StepperStatus BoardStepper::status() {
  const std::lock_guard<std::mutex> lock(mutex_);
  return status_;
}

}  // namespace ai_maker
