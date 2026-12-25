#include "device_core.h"
#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <initializer_list>

namespace ai_maker {
namespace {

void reject(JsonDocument& response, const char* code, const std::string& message) {
  response["ok"] = false;
  response["code"] = code;
  response["message"] = message;
  response.remove("data");
}

bool expired(uint32_t now_ms, uint32_t deadline_ms) {
  return static_cast<int32_t>(now_ms - deadline_ms) >= 0;
}

bool allowedKeys(JsonObjectConst args, std::initializer_list<const char*> keys) {
  for (const auto entry : args) {
    if (std::none_of(keys.begin(), keys.end(), [&](const char* key) { return entry.key() == key; })) return false;
  }
  return true;
}

bool number(JsonVariantConst item, int minimum, int maximum, int& value) {
  if (!item.is<int>() || item.is<bool>()) return false;
  value = item.as<int>();
  return value >= minimum && value <= maximum;
}

bool optionalNumber(JsonVariantConst item, int minimum, int maximum, int& value) {
  return item.isUnbound() || number(item, minimum, maximum, value);
}

bool optionalFlag(JsonVariantConst item, bool& value) {
  if (item.isUnbound()) return true;
  if (!item.is<bool>()) return false;
  value = item.as<bool>();
  return true;
}

bool motorName(JsonVariantConst item, std::string& name) {
  if (!item.is<const char*>()) return false;
  const auto value = item.as<JsonString>();
  if (value.size() == 0 || value.size() > 24 || std::strlen(value.c_str()) != value.size()) return false;
  name = value.c_str();
  const auto letter = [](char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); };
  return letter(name[0]) && std::all_of(name.begin() + 1, name.end(), [&](char c) {
    return letter(c) || (c >= '0' && c <= '9') || c == '_';
  });
}

const char* stepperPhase(StepperPhase phase) {
  switch (phase) {
    case StepperPhase::Idle: return "idle";
    case StepperPhase::Moving: return "moving";
    case StepperPhase::Completed: return "completed";
    case StepperPhase::Stopped: return "stopped";
    case StepperPhase::Fault: return "fault";
  }
  return "fault";
}

int direction(int speed) { return speed > 0 ? 1 : -1; }
}  // namespace

const char* DeviceCore::motionForPin(int pin) const {
  if (pin < 0) return nullptr;
  for (const auto& motor : motors_) {
    if (!motor.name.empty() && (pin == motor.pwm_pin || pin == motor.direction_pin ||
        pin == motor.other_direction_pin || pin == motor.enable_pin)) return "motor";
  }
  if (pin == esc_.pin) return "esc";
  if (pin == stepper_.spec.step_pin || pin == stepper_.spec.dir_pin || pin == stepper_.spec.enable_pin)
    return "stepper";
  return nullptr;
}

bool DeviceCore::checkMotionPins(const std::array<int, 4>& pins, JsonDocument& response) const {
  for (auto it = pins.begin(); it != pins.end(); ++it) {
    const int pin = *it;
    if (pin < 0) continue;
    if (!validPin(pin) || std::find(pins.begin(), it, pin) != it) {
      reject(response, "INVALID_ARGUMENT", "Motion GPIOs must exist and be distinct");
      return false;
    }
    const auto owner = pinOwner(pin);
    if (!owner.empty()) {
      reject(response, "RESOURCE_CONFLICT", "GPIO " + std::to_string(pin) + " is claimed by " + owner);
      return false;
    }
  }
  return true;
}

bool DeviceCore::releaseMotionPins(const std::array<int, 4>& pins) {
  bool ok = true;
  for (int pin : pins) {
    if (pin < 0) continue;
    if (hardware_.releaseMotionPin(pin)) pwm_[pin] = {};
    else ok = false;
  }
  return ok;
}

bool DeviceCore::motionPwmAvailable(int pin, int frequency_hz) const {
  const size_t limit = display_.enabled && display_.backlight >= 0 ? 3 : 4;
  const auto used = std::count_if(pwm_.begin(), pwm_.end(), [](const auto& slot) { return slot.requested_hz != 0; });
  return static_cast<size_t>(used) < limit && pwmFrequencyAvailable(pin, frequency_hz);
}

void DeviceCore::configureMotor(JsonObjectConst args, JsonDocument& response, MotorState& motor) {
  MotorState next;
  next.timeout_ms = 500;
  next.reversal_ms = 20;
  int frequency = kDefaultPwmHz;
  int timeout = next.timeout_ms, reversal = next.reversal_ms;
  int direction_pin = -1, in1 = -1, in2 = -1;
  if (!allowedKeys(args, {"name", "pwm_pin", "dir_pin", "in1_pin", "in2_pin", "enable_pin",
                          "enable_active_low", "frequency", "timeout_ms", "reversal_ms"}) ||
      !motorName(args["name"], next.name) || !number(args["pwm_pin"], 0, 48, next.pwm_pin) ||
      !optionalNumber(args["dir_pin"], 0, 48, direction_pin) ||
      !optionalNumber(args["in1_pin"], 0, 48, in1) || !optionalNumber(args["in2_pin"], 0, 48, in2) ||
      !optionalNumber(args["enable_pin"], 0, 48, next.enable_pin) ||
      !optionalFlag(args["enable_active_low"], next.enable_active_low) ||
      !optionalNumber(args["frequency"], 100, 50000, frequency) ||
      !optionalNumber(args["timeout_ms"], 50, kLeaseMs, timeout) ||
      !optionalNumber(args["reversal_ms"], 5, 1000, reversal) ||
      (direction_pin < 0 ? (in1 < 0 || in2 < 0) : (in1 >= 0 || in2 >= 0)))
    return reject(response, "INVALID_ARGUMENT", "Expected PWM with DIR or IN1 and IN2 and valid motion parameters");
  next.direction_pin = direction_pin < 0 ? in1 : direction_pin;
  next.other_direction_pin = in2;
  next.timeout_ms = timeout;
  const std::array<int, 4> pins{{next.pwm_pin, next.direction_pin, next.other_direction_pin, next.enable_pin}};
  if (!checkMotionPins(pins, response)) return;
  if (!motionPwmAvailable(next.pwm_pin, frequency))
    return reject(response, "RESOURCE_CONFLICT", "Motor PWM cannot share the available channels or timers");

  motor = next;
  PwmTiming timing;
  const bool initialized =
      (next.enable_pin < 0 || hardware_.configurePin(next.enable_pin, PinMode::Output, next.enable_active_low)) &&
      hardware_.configurePin(next.direction_pin, PinMode::Output, 0) &&
      (next.other_direction_pin < 0 || hardware_.configurePin(next.other_direction_pin, PinMode::Output, 0)) &&
      hardware_.configureMotionPwm(next.pwm_pin, frequency, timing) && timing.frequency_hz > 0;
  if (!initialized) {
    if (releaseMotionPins(pins)) motor = {};
    else motor.fault = true;
    return reject(response, "HARDWARE_ERROR", "Motor setup failed; release any retained GPIO before reuse");
  }
  // LEDC applies a new duty at the next PWM cycle. A reverse command must
  // wait for the old PWM cycle to finish even without a separate EN pin.
  const int cycle_ms = (1000 + timing.frequency_hz - 1) / timing.frequency_hz;
  motor.pwm_cycle_ms = cycle_ms + 1;
  motor.reversal_ms = std::max(reversal, cycle_ms + 1);
  motor.ready = true;
  pwm_[next.pwm_pin] = {frequency, timing, 0};
  auto data = response["data"].as<JsonObject>();
  data["configured"] = true;
  data["frequency_hz"] = timing.frequency_hz;
  data["reversal_ms"] = motor.reversal_ms;
  reportMotor(data, motor);
}

bool DeviceCore::idleMotor(MotorState& motor, uint32_t now_ms) {
  if (!motor.ready) return !motor.fault;
  const auto started = hardware_.monotonicMs();
  bool ok = motor.enable_pin < 0 || hardware_.writeDigital(motor.enable_pin, motor.enable_active_low);
  const bool pwm_off = motor.signal_cut ||
      hardware_.writePwm(motor.pwm_pin, 0, pwm_[motor.pwm_pin].timing.resolution_bits);
  if (!pwm_off) motor.signal_cut = hardware_.cutMotionPwm(motor.pwm_pin);
  ok = pwm_off && ok;
  if (motor.other_direction_pin >= 0) {
    if (!hardware_.writeDigital(motor.direction_pin, 0)) ok = false;
    if (!hardware_.writeDigital(motor.other_direction_pin, 0)) ok = false;
  }
  // In PWM+DIR mode leave DIR alone while the last PWM cycle drains.
  if (motor.speed != 0) motor.stopped_ms = now_ms + (hardware_.monotonicMs() - started);
  motor.speed = motor.requested_speed = 0;
  if (!ok) motor.fault = true;
  return ok;
}

bool DeviceCore::motorWaiting(const MotorState& motor, uint32_t now_ms) const {
  if (!motor.requested_speed || motor.speed || !motor.last_direction) return false;
  // Even a same-direction restart must allow a previously queued PWM=0
  // to take effect before enabling the bridge.
  const bool reverse = motor.last_direction != direction(motor.requested_speed);
  const auto wait_ms = reverse ? motor.reversal_ms : motor.pwm_cycle_ms;
  return !expired(now_ms, motor.stopped_ms + wait_ms);
}

bool DeviceCore::driveMotor(MotorState& motor, int speed) {
  bool ok = true;
  if (motor.speed == 0) {
    const int forward = speed > 0;
    ok = hardware_.writeDigital(motor.direction_pin, forward) &&
        (motor.other_direction_pin < 0 || hardware_.writeDigital(motor.other_direction_pin, !forward));
  }
  if (ok) ok = hardware_.writePwm(motor.pwm_pin, std::abs(speed), pwm_[motor.pwm_pin].timing.resolution_bits);
  if (ok && motor.speed == 0 && motor.enable_pin >= 0)
    ok = hardware_.writeDigital(motor.enable_pin, !motor.enable_active_low);
  if (!ok) {
    motor.fault = true;
    idleMotor(motor, 0);  // Fault prevents re-arming or reversal until release.
    return false;
  }
  motor.speed = speed;
  motor.last_direction = direction(speed);
  return true;
}

bool DeviceCore::releaseMotor(MotorState& motor, uint32_t now_ms) {
  if (motor.ready && !idleMotor(motor, now_ms)) return false;
  motor.ready = false;
  if (!releaseMotionPins({{motor.pwm_pin, motor.direction_pin, motor.other_direction_pin, motor.enable_pin}})) {
    motor.fault = true;
    return false;
  }
  motor = {};
  return true;
}

void DeviceCore::reportMotor(JsonObject data, const MotorState& motor) const {
  data["name"] = motor.name;
  data["state"] = motor.fault ? "fault" : motor.timed_out ? "timed_out" :
      motor.speed ? "driving" : !motor.requested_speed ? "idle" :
      motor.last_direction == direction(motor.requested_speed) ? "restarting" : "reversing";
  data["speed"] = motor.speed;
  data["requested_speed"] = motor.requested_speed;
  data["physical_verified"] = false;
}

void DeviceCore::configureStepper(JsonObjectConst args, JsonDocument& response) {
  StepperSpec spec;
  if (!allowedKeys(args, {"step_pin", "dir_pin", "enable_pin", "enable_active_low", "max_speed", "acceleration"}) ||
      !number(args["step_pin"], 0, 48, spec.step_pin) || !number(args["dir_pin"], 0, 48, spec.dir_pin) ||
      !number(args["enable_pin"], 0, 48, spec.enable_pin) ||
      !optionalFlag(args["enable_active_low"], spec.enable_active_low) ||
      !optionalNumber(args["max_speed"], 20, 2000, spec.max_speed) ||
      !optionalNumber(args["acceleration"], 10, 10000, spec.acceleration))
    return reject(response, "INVALID_ARGUMENT", "Expected STEP, DIR, EN and valid speed and acceleration");
  if (!checkMotionPins({{spec.step_pin, spec.dir_pin, spec.enable_pin, -1}}, response)) return;
  stepper_.spec = spec;
  if (!hardware_.startStepper(spec)) {
    if (!releaseStepper()) stepper_.fault = true;
    return reject(response, "HARDWARE_ERROR", "Stepper setup failed; release any retained GPIO before reuse");
  }
  stepper_.ready = true;
  auto data = response["data"].as<JsonObject>();
  data["configured"] = true;
  reportStepper(data);
}

bool DeviceCore::releaseStepper() {
  if (!hardware_.releaseStepper()) {
    stepper_.fault = true;
    return false;
  }
  stepper_.ready = false;
  const auto& pins = stepper_.spec;
  if (!releaseMotionPins({{pins.step_pin, pins.dir_pin, pins.enable_pin, -1}})) {
    stepper_.fault = true;
    return false;
  }
  stepper_ = {};
  return true;
}

void DeviceCore::reportStepper(JsonObject data) {
  const auto status = hardware_.stepperStatus();
  data["state"] = stepper_.fault ? "fault" : stepper_.timed_out ? "timed_out" : stepperPhase(status.phase);
  data["requested_steps"] = status.requested_steps;
  data["emitted_steps"] = status.emitted_steps;
  data["physical_verified"] = false;
}

void DeviceCore::configureEsc(JsonObjectConst args, JsonDocument& response) {
  EscState next;
  int arm = next.arm_ms, timeout = next.timeout_ms;
  if (!allowedKeys(args, {"pin", "idle_us", "max_us", "arm_ms", "timeout_ms"}) ||
      !number(args["pin"], 0, 48, next.pin) || !optionalNumber(args["idle_us"], 900, 1500, next.idle_us) ||
      !optionalNumber(args["max_us"], 1000, 2200, next.max_us) || next.max_us <= next.idle_us ||
      !optionalNumber(args["arm_ms"], 500, 5000, arm) ||
      !optionalNumber(args["timeout_ms"], 50, kLeaseMs, timeout))
    return reject(response, "INVALID_ARGUMENT", "Expected a pin and valid idle, pulse and timing limits");
  if (!checkMotionPins({{next.pin, -1, -1, -1}}, response)) return;
  if (!motionPwmAvailable(next.pin, kServoPwmHz))
    return reject(response, "RESOURCE_CONFLICT", "ESC PWM cannot share the available channels or timers");
  next.arm_ms = arm;
  next.timeout_ms = timeout;
  esc_ = next;
  PwmTiming timing;
  if (!hardware_.configureMotionPwm(esc_.pin, kServoPwmHz, timing) || timing.frequency_hz != kServoPwmHz) {
    if (releaseMotionPins({{esc_.pin, -1, -1, -1}})) esc_ = {};
    else esc_.phase = EscPhase::Fault;
    return reject(response, "HARDWARE_ERROR", "ESC could not set up 50 Hz PWM");
  }
  pwm_[esc_.pin] = {kServoPwmHz, timing, 0};
  esc_.ready = true;
  if (!setEscThrottle(0)) return reject(response, "HARDWARE_ERROR", "ESC idle signal failed");
  auto data = response["data"].as<JsonObject>();
  data["configured"] = true;
  reportEsc(data);
}

bool DeviceCore::setEscThrottle(int throttle) {
  const int usec = esc_.idle_us + ((esc_.max_us - esc_.idle_us) * throttle + 50) / 100;
  const auto& timing = pwm_[esc_.pin].timing;
  if (hardware_.writePwm(esc_.pin, usec * timing.frequency_hz / 10000.0, timing.resolution_bits)) {
    esc_.throttle = throttle;
    return true;
  }
  esc_.signal_cut = hardware_.cutMotionPwm(esc_.pin);
  esc_.phase = EscPhase::Fault;
  esc_.throttle = 0;
  return false;
}

bool DeviceCore::idleEsc(EscPhase phase) {
  if (!esc_.ready || esc_.signal_cut) return true;
  if (!setEscThrottle(0)) return false;
  if (esc_.phase != EscPhase::Fault) esc_.phase = phase;
  return true;
}

bool DeviceCore::releaseEsc() {
  std::unique_lock<std::mutex> lock(motion_mutex_);
  if (esc_.pin < 0) return true;
  if (!idleEsc(EscPhase::Disarmed)) return false;
  if (esc_.ready && !esc_.signal_cut) {
    // Leave more than a 50 Hz period for a complete idle pulse. Other
    // drives remain supervised while this foreground request waits.
    lock.unlock();
    hardware_.waitEscIdleFrames();
    lock.lock();
  }
  esc_.ready = false;
  if (!releaseMotionPins({{esc_.pin, -1, -1, -1}})) {
    esc_.phase = EscPhase::Fault;
    return false;
  }
  esc_ = {};
  return true;
}

void DeviceCore::reportEsc(JsonObject data) const {
  constexpr const char* names[] = {"disarmed", "arming", "armed", "timed_out", "fault"};
  data["state"] = names[static_cast<size_t>(esc_.phase)];
  data["throttle"] = esc_.throttle;
  if (esc_.phase == EscPhase::Fault) data["pulse_us"] = nullptr;
  else data["pulse_us"] = esc_.idle_us + ((esc_.max_us - esc_.idle_us) * esc_.throttle + 50) / 100;
  data["physical_verified"] = false;
}

void DeviceCore::serviceMotion(uint32_t now_ms) {
  const auto started = hardware_.monotonicMs();
  const auto clock = [&] { return now_ms + (hardware_.monotonicMs() - started); };
  const auto leaseExpired = [&](uint32_t time_ms) {
    return expired(time_ms, motion_session_deadline_ms_.load());
  };
  for (auto& motor : motors_) {
    if (!motor.ready || !motor.requested_speed || motor.fault || motor.timed_out) continue;
    const auto time_ms = clock();
    if (leaseExpired(time_ms) || expired(time_ms, motor.deadline_ms)) {
      idleMotor(motor, time_ms);
      motor.timed_out = true;
    } else if (!motor.speed && !motorWaiting(motor, time_ms)) {
      driveMotor(motor, motor.requested_speed);
    }
  }
  if (esc_.ready) {
    const auto time_ms = clock();
    if ((esc_.phase == EscPhase::Arming || esc_.phase == EscPhase::Armed) && leaseExpired(time_ms)) {
      idleEsc(EscPhase::TimedOut);
    } else if (esc_.phase == EscPhase::Arming && expired(time_ms, esc_.deadline_ms)) {
      esc_.phase = EscPhase::Armed;
    } else if (esc_.phase == EscPhase::Armed && esc_.throttle && expired(time_ms, esc_.deadline_ms)) {
      idleEsc(EscPhase::TimedOut);
    }
  }
  if (leaseExpired(clock()) && stepper_.ready && hardware_.stepperStatus().phase == StepperPhase::Moving) {
    stepper_.timed_out = true;
    if (!hardware_.stopStepper()) stepper_.fault = true;
  }
}

void DeviceCore::checkMotionTimeouts(uint32_t now_ms, bool from_timer) {
  if (!hardware_.motionAvailable()) return;
  const auto started = hardware_.monotonicMs();
  std::unique_lock<std::mutex> lock(motion_mutex_, std::defer_lock);
  if (from_timer) {
    // The same ESP timer task dispatches STEP alarms. Keep it running if the
    // foreground is configuring or releasing a drive.
    if (!lock.try_lock()) return;
  } else {
    lock.lock();
  }
  serviceMotion(now_ms + (hardware_.monotonicMs() - started));
}

bool DeviceCore::stopMotionOutputs() {
  bool ok = true;
  {
    std::lock_guard<std::mutex> lock(motion_mutex_);
    const auto now_ms = hardware_.monotonicMs();
    if (!idleEsc(EscPhase::Disarmed)) ok = false;
    if (stepper_.ready && !hardware_.stopStepper()) ok = false;
    std::array<bool, 2> idle{};
    for (size_t i = 0; i < motors_.size(); ++i) {
      auto& motor = motors_[i];
      idle[i] = !motor.ready || idleMotor(motor, now_ms);
      if (!idle[i]) ok = false;
    }
    for (size_t i = 0; i < motors_.size(); ++i) {
      if (idle[i] && !motors_[i].name.empty() && !releaseMotor(motors_[i], now_ms)) ok = false;
    }
    if (stepper_.spec.step_pin >= 0 && !releaseStepper()) ok = false;
  }
  if (!releaseEsc()) ok = false;
  return ok;
}

bool DeviceCore::dispatchMotion(const std::string& op, JsonObjectConst args, JsonDocument& response, uint32_t now_ms) {
  const bool motor_op = op.compare(0, 6, "motor.") == 0;
  const bool stepper_op = op.compare(0, 8, "stepper.") == 0;
  const bool esc_op = op.compare(0, 4, "esc.") == 0;
  if (!motor_op && !stepper_op && !esc_op) return false;
  const auto fail = [&](const char* code, const char* message) { reject(response, code, message); return true; };
  if (!hardware_.motionAvailable()) return fail("UNSUPPORTED_CAPABILITY", "Board motion timer is unavailable");
  const auto action = op.substr(motor_op ? 6 : stepper_op ? 8 : 4);
  if (maintenance_ && action != "release" && action != "status")
    return fail("MAINTENANCE_REQUIRED", "Leave maintenance before starting motion");
  auto data = response["data"].as<JsonObject>();
  if (esc_op && action == "release") {
    if (args.size()) return fail("INVALID_ARGUMENT", "release takes no arguments");
    if (!releaseEsc()) return fail("HARDWARE_ERROR", "Could not release ESC; GPIO claim retained");
    data["released"] = true;
    return true;
  }
  const auto started = hardware_.monotonicMs();
  std::lock_guard<std::mutex> lock(motion_mutex_);
  serviceMotion(now_ms + (hardware_.monotonicMs() - started));
  now_ms += hardware_.monotonicMs() - started;
  if (motor_op) {
    std::string name;
    if (!motorName(args["name"], name)) return fail("INVALID_ARGUMENT", "A valid motor name is required");
    auto motor = std::find_if(motors_.begin(), motors_.end(), [&](const auto& slot) { return slot.name == name; });
    if (action == "setup") {
      if (motor != motors_.end()) return fail("RESOURCE_CONFLICT", "Release this motor before changing its wiring");
      motor = std::find_if(motors_.begin(), motors_.end(), [](const auto& slot) { return slot.name.empty(); });
      if (motor == motors_.end()) return fail("RESOURCE_CONFLICT", "The two motor slots are occupied");
      configureMotor(args, response, *motor);
      return true;
    }
    if (action == "release") {
      if (args.size() != 1) return fail("INVALID_ARGUMENT", "Expected only the motor name");
      if (motor != motors_.end() && !releaseMotor(*motor, now_ms))
        return fail("HARDWARE_ERROR", "Motor could not be released; GPIO claim retained");
      data["released"] = true;
      return true;
    }
    if (motor == motors_.end()) return fail("INVALID_ARGUMENT", "Configure the motor first");
    if (action != "write" && args.size() != 1) return fail("INVALID_ARGUMENT", "Expected only the motor name");
    if (action == "stop" || action == "arm") {
      if (action == "arm" && motor->fault) return fail("HARDWARE_ERROR", "Release the motor after a driver fault");
      if (!idleMotor(*motor, now_ms)) return fail("HARDWARE_ERROR", "Motor idle failed");
      if (action == "arm") motor->timed_out = false;
    } else if (action == "write") {
      int speed;
      if (args.size() != 2 || !number(args["speed"], -100, 100, speed))
        return fail("INVALID_ARGUMENT", "Motor speed must be an integer from -100 to 100");
      if (motor->fault) return fail("HARDWARE_ERROR", "Release the motor after a driver fault");
      if (motor->timed_out) return fail("OUTPUT_GUARD_LATCHED", "Arm the motor before writing speed");
      const auto before_idle = hardware_.monotonicMs();
      if ((!speed || (motor->speed && direction(motor->speed) != direction(speed))) && !idleMotor(*motor, now_ms))
        return fail("HARDWARE_ERROR", "Motor idle failed");
      now_ms += hardware_.monotonicMs() - before_idle;
      motor->requested_speed = speed;
      motor->deadline_ms = now_ms + motor->timeout_ms;
      if (speed && !motorWaiting(*motor, now_ms) && !driveMotor(*motor, speed))
        return fail("HARDWARE_ERROR", "Motor output failed");
    } else if (action != "status") return fail("UNSUPPORTED_OPERATION", "Unknown motor operation");
    reportMotor(data, *motor);
    return true;
  }
  if (stepper_op) {
    if (action == "setup") {
      if (stepper_.spec.step_pin >= 0) return fail("RESOURCE_CONFLICT", "Release the stepper before changing its wiring");
      configureStepper(args, response);
      return true;
    }
    if (action != "move" && args.size()) return fail("INVALID_ARGUMENT", "This stepper operation takes no arguments");
    if (action == "release") {
      if (stepper_.spec.step_pin >= 0 && !releaseStepper())
        return fail("HARDWARE_ERROR", "Stepper could not be released; GPIO claim retained");
      data["released"] = true;
      return true;
    }
    if (stepper_.spec.step_pin < 0) return fail("INVALID_ARGUMENT", "Configure the stepper first");
    if (action == "move") {
      int steps;
      if (args.size() != 1 || !number(args["steps"], -200000, 200000, steps) || !steps)
        return fail("INVALID_ARGUMENT", "Expected a nonzero relative count within 200000 steps");
      const auto phase = hardware_.stepperStatus().phase;
      if (phase == StepperPhase::Moving) return fail("DEVICE_BUSY", "The current stepper move is still running");
      if (!stepper_.ready || stepper_.fault || phase == StepperPhase::Fault)
        return fail("HARDWARE_ERROR", "Release the stepper after a driver fault");
      if (stepper_.timed_out) return fail("OUTPUT_GUARD_LATCHED", "Release and configure the stepper after lease expiry");
      if (!hardware_.moveStepper(steps)) return fail("HARDWARE_ERROR", "Stepper motion could not start");
    } else if (action == "stop") {
      if (!stepper_.ready || !hardware_.stopStepper()) return fail("HARDWARE_ERROR", "Stepper stop failed");
    } else if (action != "status") return fail("UNSUPPORTED_OPERATION", "Unknown stepper operation");
    reportStepper(data);
    return true;
  }
  if (action == "setup") {
    if (esc_.pin >= 0) return fail("RESOURCE_CONFLICT", "Release the ESC before changing its wiring");
    configureEsc(args, response);
    return true;
  }
  if (esc_.pin < 0) return fail("INVALID_ARGUMENT", "Configure the ESC first");
  if (action != "write" && args.size()) return fail("INVALID_ARGUMENT", "This ESC operation takes no arguments");
  if (action == "arm" || action == "disarm") {
    if (!esc_.ready || esc_.phase == EscPhase::Fault) return fail("HARDWARE_ERROR", "Release the ESC after a driver fault");
    const auto before_idle = hardware_.monotonicMs();
    if (!idleEsc(action == "arm" ? EscPhase::Arming : EscPhase::Disarmed))
      return fail("HARDWARE_ERROR", "ESC idle signal failed");
    if (action == "arm") esc_.deadline_ms = now_ms + (hardware_.monotonicMs() - before_idle) + esc_.arm_ms + 20;
  } else if (action == "write") {
    int throttle;
    if (args.size() != 1 || !number(args["throttle"], 0, 100, throttle))
      return fail("INVALID_ARGUMENT", "ESC throttle must be an integer from 0 to 100");
    if (esc_.phase == EscPhase::Fault) return fail("HARDWARE_ERROR", "Release the ESC after a driver fault");
    if (esc_.phase != EscPhase::Armed) return fail("OUTPUT_GUARD_LATCHED", "Arm the ESC and wait for idle arming to finish");
    if (!setEscThrottle(throttle)) return fail("HARDWARE_ERROR", "ESC throttle write failed");
    esc_.deadline_ms = now_ms + esc_.timeout_ms;
  } else if (action != "status") return fail("UNSUPPORTED_OPERATION", "Unknown ESC operation");
  reportEsc(data);
  return true;
}

}  // namespace ai_maker
