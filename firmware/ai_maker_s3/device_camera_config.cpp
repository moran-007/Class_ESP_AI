#include "device_core.h"
#include <algorithm>

namespace ai_maker {
namespace {
constexpr const char* kPinNames[] = {
    "xclk", "pclk", "sda", "scl", "vsync", "href", "d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "pwdn", "reset"};

void fail(JsonDocument& reply, const char* code, const std::string& message) {
  reply["ok"] = false; reply["code"] = code; reply["message"] = message; reply.remove("data");
}

void writeConfig(JsonObject target, const CameraConfig& config) {
  target["profile"] = config.profile == CameraProfile::Onboard ? "n16r8-cam" :
      config.profile == CameraProfile::External ? "external" : "none";
  auto pins = target["pins"].to<JsonObject>();
  if (config.profile == CameraProfile::None) return;
  for (size_t i = 0; i < config.pins.size(); ++i) pins[kPinNames[i]] = config.pins[i];
}

bool parseConfig(JsonObjectConst source, CameraConfig& config, bool stored = false) {
  if (!source["profile"].is<const char*>() ||
      source.size() != (source["pins"].isUnbound() ? 1U : 2U)) return false;
  const auto profile = source["profile"].as<std::string>();
  const auto oldPins = source["pins"].as<JsonObjectConst>();
  if (profile == "none") {
    config.profile = CameraProfile::None;
    return source["pins"].isUnbound() || (stored && !oldPins.isNull() && oldPins.size() == 0);
  }
  if (profile == "n16r8-cam") {
    config.profile = CameraProfile::Onboard;
    if (kBuiltinRgbPin == 38 || (!stored && !source["pins"].isUnbound())) return false;
    if (!source["pins"].isUnbound()) {
      if (oldPins.size() != kDefaultCameraPins.size()) return false;
      for (size_t i = 0; i < kDefaultCameraPins.size(); ++i)
        if (!oldPins[kPinNames[i]].is<int>() || oldPins[kPinNames[i]] != kDefaultCameraPins[i]) return false;
    }
    return true;
  }
  if (profile != "external") return false;
  config.profile = CameraProfile::External;
  if (source["pins"].isUnbound()) return true;
  if (oldPins.isNull()) return false;
  size_t fields = 0;
  for (size_t i = 0; i < config.pins.size(); ++i) {
    const auto value = oldPins[kPinNames[i]];
    if (i >= Pwdn && value.isUnbound()) continue;
    if (!value.is<int>() || value.is<bool>()) return false;
    ++fields;
    const int pin = value.as<int>();
    if (i >= Pwdn && pin == -1) continue;
    if (!DeviceCore::validPin(pin) || DeviceCore::reservedPin(pin)) return false;
    const auto end = config.pins.begin() + i;
    if (std::find(config.pins.begin(), end, pin) != end) return false;
    config.pins[i] = pin;
  }
  return fields == oldPins.size();
}
}  // namespace

bool DeviceCore::activeCameraPin(int pin) const {
  return pin >= 0 && cameraEnabled() &&
      std::find(camera_config_.pins.begin(), camera_config_.pins.end(), pin) != camera_config_.pins.end();
}

bool DeviceCore::pinReserved(int pin) const {
  return reservedPin(pin) || activeCameraPin(pin) || activeOnboardSdPin(pin);
}

bool DeviceCore::cameraConfigCompatible(const CameraConfig& candidate, std::string& error) {
  const auto previous = camera_config_;
  camera_config_ = candidate;
  for (int pin = 0; pin <= 48; ++pin) {
    if (!(activeCameraPin(pin) || activeOnboardSdPin(pin))) continue;
    if (modes_[pin] != PinMode::Unset || audioPin(pin) || sdPin(pin) || servoForPin(pin) ||
        wirelessIndicatorPin(pin) || peripheralForPin(pin)) {
      error = "GPIO " + std::to_string(pin) + " is in use";
      break;
    }
  }
  std::array<ServoSpec, kMaxServos> servos{};
  size_t count = 0;
  DisplaySpec display;
  if (error.empty()) {
    JsonDocument saved;
    writeSavedConfig(saved.to<JsonObject>());
    parseConfig(saved.as<JsonObjectConst>(), servos, count, display, error, true, true);
  }
  if (error.empty()) {
    JsonDocument live;
    writeConfig(live.to<JsonObject>());
    parseConfig(live.as<JsonObjectConst>(), servos, count, display, error, true, true);
  }
  if (error.empty() && !program_.canonical.empty()) {
    ProgramModel program;
    validateProgram(program_.canonical, program, error);
  }
  camera_config_ = previous;
  return error.empty();
}

void DeviceCore::loadCameraConfig() {
  if (hardware_.loadCameraSensorPid() == kOv3660Pid) camera_config_.expected_sensor_pid = kOv3660Pid;
  const auto stored = hardware_.loadCameraConfig();
  if (stored.empty()) return;
  JsonDocument doc;
  CameraConfig candidate;
  candidate.expected_sensor_pid = camera_config_.expected_sensor_pid;
  if (stored.size() > 384 || deserializeJson(doc, stored) ||
      !ai_maker::parseConfig(doc.as<JsonObjectConst>(), candidate, true)) {
    camera_config_error_ = "CAMERA_CONFIG_INVALID";
    return;
  }
  std::string error;
  if (!cameraConfigCompatible(candidate, error)) {
    camera_config_error_ = "RESOURCE_CONFLICT: " + error;
    return;
  }
  camera_config_ = candidate;
  if (onboardCamera()) sd_spec_ = camSdSpec();
  hardware_.applyCameraConfig(camera_config_);
}

void DeviceCore::dispatchCameraConfig(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!kUnifiedBoard) return fail(response, "UNSUPPORTED_CAPABILITY", "Use the unified N16R8 firmware");
  if (op == "camera.config.get") {
    if (args.size()) return fail(response, "INVALID_ARGUMENT", "Camera config query takes no arguments");
  } else {
    if (!maintenance_) return fail(response, "MAINTENANCE_REQUIRED", "Enter maintenance to change camera wiring");
    if (storage_fault_) return fail(response, "STORAGE_ERROR", "Repair teaching configuration before changing camera wiring");
    if (program_context_active_) return fail(response, "RESOURCE_CONFLICT", "Release Program outputs before changing camera wiring");
    if (sd_claimed_) return fail(response, "RESOURCE_CONFLICT", "Release SD resources before changing camera wiring");
    CameraConfig candidate;
    candidate.expected_sensor_pid = camera_config_.expected_sensor_pid;
    if (!ai_maker::parseConfig(args, candidate))
      return fail(response, "INVALID_ARGUMENT", "Invalid camera profile or GPIO assignment");
    std::string error;
    if (!cameraConfigCompatible(candidate, error)) return fail(response, "RESOURCE_CONFLICT", error);
    const auto started = hardware_.monotonicMs();
    const bool released = releaseCameraDevice();
    last_seen_ms_ += hardware_.monotonicMs() - started;
    if (!released) return fail(response, "HARDWARE_ERROR", "Could not release the previous camera");
    JsonDocument record;
    ai_maker::writeConfig(record.to<JsonObject>(), candidate);
    std::string stored;
    serializeJson(record, stored);
    if (!hardware_.saveCameraConfig(stored))
      return fail(response, "STORAGE_ERROR", "Could not save camera wiring");
    camera_config_ = candidate;
    camera_config_error_.clear();
    sd_spec_ = onboardCamera() ? camSdSpec() : SdSpec{};
    sd_report_ = {};
    hardware_.applyCameraConfig(camera_config_);
  }
  auto data = response["data"].as<JsonObject>();
  ai_maker::writeConfig(data, camera_config_);
  if (!camera_config_error_.empty()) data["error"] = camera_config_error_;
}

void DeviceCore::dispatchCameraSensor(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!kUnifiedBoard) return fail(response, "UNSUPPORTED_CAPABILITY", "Use the unified N16R8 firmware");
  if (op == "camera.sensor.get") {
    if (args.size()) return fail(response, "INVALID_ARGUMENT", "Sensor preset query takes no arguments");
  } else {
    if (!maintenance_) return fail(response, "MAINTENANCE_REQUIRED", "Enter maintenance to save the sensor preset");
    if (storage_fault_) return fail(response, "STORAGE_ERROR", "Repair teaching configuration before saving the sensor preset");
    const auto model = args["model"].as<std::string>();
    if (args.size() != 1 || (model != "auto" && model != "ov3660"))
      return fail(response, "INVALID_ARGUMENT", "Sensor preset must be auto or ov3660");
    const uint16_t pid = model == "ov3660" ? kOv3660Pid : 0;
    if (pid != camera_config_.expected_sensor_pid) {
      const auto started = hardware_.monotonicMs();
      const bool released = releaseCameraDevice();
      last_seen_ms_ += hardware_.monotonicMs() - started;
      if (!released) return fail(response, "HARDWARE_ERROR", "Could not release the previous camera");
      if (!hardware_.saveCameraSensorPid(pid))
        return fail(response, "STORAGE_ERROR", "Could not save the sensor preset");
      camera_config_.expected_sensor_pid = pid;
      hardware_.applyCameraConfig(camera_config_);
    }
  }
  response["data"]["model"] = camera_config_.expected_sensor_pid == kOv3660Pid ? "ov3660" : "auto";
}
}  // namespace ai_maker
