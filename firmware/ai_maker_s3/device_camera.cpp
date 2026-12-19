#include "device_core.h"
#include <algorithm>

namespace ai_maker {
namespace {
void fail(JsonDocument& reply, const char* code, const char* message) {
  reply["ok"] = false; reply["code"] = code; reply["message"] = message; reply.remove("data");
}

bool uint32(JsonVariantConst value) { return value.is<uint32_t>() && !value.is<bool>(); }

}  // namespace

bool DeviceCore::releaseCameraDevice() {
  if (camera_wifi_active_) {
    if (!hardware_.stopCameraWifi()) return false;
    camera_wifi_active_ = false;
  }
  camera_web_active_ = false;
  camera_web_ip_.clear();
  camera_frame_ = {};
  return !(kOnboardCamera || kUnifiedBoard) || hardware_.releaseCamera();
}

void DeviceCore::tickCameraWeb(uint32_t now_ms) {
  const bool allowed = session_.empty() && !maintenance_ && !storage_fault_ && !reset_pending_ && camera_web_enabled_ &&
                       hardware_.wifiAvailable() && !wifi_ip_.empty();
  if (camera_web_active_ && (!allowed || camera_web_ip_ != wifi_ip_)) {
    if (!releaseCameraDevice()) camera_web_error_ = "HARDWARE_ERROR";
  }
  // Clean up a partially started web service before the next attempt.
  if (allowed && !camera_web_active_ && static_cast<uint32_t>(now_ms - camera_web_attempt_ms_) >= 3000) {
    const auto started = hardware_.monotonicMs();
    if (releaseCameraDevice()) {
      camera_wifi_active_ = true;
      const char* error = hardware_.startCameraWeb(wifi_ip_);
      camera_web_error_ = error ? error : "";
      if (error) {
        if (!releaseCameraDevice()) camera_web_error_ = "HARDWARE_ERROR";
      } else {
        camera_web_active_ = true;
        camera_web_ip_ = wifi_ip_;
      }
    } else camera_web_error_ = "HARDWARE_ERROR";
    camera_web_attempt_ms_ = now_ms + (hardware_.monotonicMs() - started);
  }
  updateCameraWebLed(camera_web_active_, now_ms);
}

void DeviceCore::updateCameraWebLed(bool active, uint32_t now_ms) {
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb || program_running_) {
    camera_web_green_ = false;
    return;
  }
  const bool receiving = active && hardware_.cameraWebReceiving(now_ms);
  if (camera_web_green_ == receiving) return;
  const auto next = receiving ? std::array<int, 3>{{0, 8, 0}} : std::array<int, 3>{{0, 0, 0}};
  led_driver_ok_ = hardware_.writeLed(next[0], next[1], next[2]);
  if (led_driver_ok_) { led_ = next; camera_web_green_ = receiving; }
}

void DeviceCore::dispatchCamera(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!cameraEnabled()) return fail(response, "UNSUPPORTED_CAPABILITY", "Enable a camera board profile");
  auto data = response["data"].as<JsonObject>();
  if (op == "camera.web.status" || op == "camera.web.set") {
    if (op == "camera.web.set") {
      if (args.size() != 1 || !args["enabled"].is<bool>())
        return fail(response, "INVALID_ARGUMENT", "Set requires an enabled boolean");
      const bool enabled = args["enabled"].as<bool>();
      if (enabled != camera_web_enabled_ && !hardware_.saveCameraWebEnabled(enabled))
        return fail(response, "STORAGE_ERROR", "Could not save camera web settings");
      camera_web_enabled_ = enabled;
      camera_web_error_ = "";
    } else if (args.size() != 0) return fail(response, "INVALID_ARGUMENT", "Status takes no arguments");
    data["enabled"] = camera_web_enabled_;
    data["active"] = kUnifiedBoard ?
        (dashboard_active_ && camera_web_enabled_ && session_.empty() && !maintenance_ && !storage_fault_ &&
         !reset_pending_ && !camera_wifi_active_ && !programCameraTestPending()) : camera_web_active_;
    data["ip"] = wifi_ip_;
    data["port"] = 80;
    data["error"] = camera_web_error_;
    return;
  }
  if (op == "camera.wifi.stop") {
    if (args.size() != 0) return fail(response, "INVALID_ARGUMENT", "Stop takes no arguments");
    const auto started = hardware_.monotonicMs();
    const bool stopped = !camera_wifi_active_ || releaseCameraDevice();
    last_seen_ms_ += hardware_.monotonicMs() - started;
    if (!stopped) return fail(response, "HARDWARE_ERROR", "Camera Wi-Fi cleanup failed");
    data["stopped"] = true;
    return;
  }
  if (camera_wifi_active_) return fail(response, "RESOURCE_CONFLICT", "Stop the camera Wi-Fi endpoint first");
  if (op == "camera.release") {
    if (args.size() != 0) return fail(response, "INVALID_ARGUMENT", "Release takes no arguments");
    if (!releaseCameraDevice()) return fail(response, "HARDWARE_ERROR", "Camera cleanup failed");
    data["released"] = true;
    return;
  }
  if (op == "camera.capture" || op == "camera.wifi.start") {
    if (storage_fault_) return fail(response, "STORAGE_ERROR", "Repair the teaching configuration first");
    const auto format = args["format"].as<std::string>();
    if (args.size() != 1 || (format != "auto" && format != "jpeg" && format != "rgb565"))
      return fail(response, "INVALID_ARGUMENT", "format must be auto, jpeg or rgb565");
    if (camera_frame_.bytes) return fail(response, "RESOURCE_CONFLICT", "Release the previous frame first");
    const auto requested = format == "jpeg" ? CameraFormat::Jpeg :
        format == "rgb565" ? CameraFormat::Rgb565 : CameraFormat::Auto;
    const auto started = hardware_.monotonicMs();
    if (op == "camera.wifi.start") {
      if (!hardware_.wifiAvailable() || wifi_ip_.empty())
        return fail(response, "CAMERA_WIFI_NOT_READY", "Connect the camera board to Wi-Fi first");
      std::string token;
      uint16_t port = 0;
      camera_wifi_active_ = true;  // Failed starts may still require cleanup.
      const char* error = hardware_.startCameraWifi(requested, token, port);
      if (error) {
        if (!releaseCameraDevice()) error = "HARDWARE_ERROR";
        last_seen_ms_ += hardware_.monotonicMs() - started;
        return fail(response, error, "Camera Wi-Fi start failed");
      }
      last_seen_ms_ += hardware_.monotonicMs() - started;
      data["ip"] = wifi_ip_; data["port"] = port; data["token"] = token;
      return;
    }
    const char* error = hardware_.captureCamera(requested, camera_frame_);
    if (!error && (!camera_frame_.bytes || camera_frame_.size == 0 || camera_frame_.size > kMaxCameraBytes))
      error = "CAMERA_FRAME_INVALID";
    if (error) {
      const int driver_error = camera_frame_.driver_error;
      std::string message = "Camera capture failed";
      if (driver_error != 0) message += " (driver code " + std::to_string(driver_error) + ")";
      if (!releaseCameraDevice()) error = "HARDWARE_ERROR";
      last_seen_ms_ += hardware_.monotonicMs() - started;
      return fail(response, error, message.c_str());
    }
    const auto& frame = camera_frame_;
    if (++camera_frame_id_ == 0) ++camera_frame_id_;
    data["frame_id"] = camera_frame_id_;
    data["pixel_format"] = frame.format == CameraFormat::Jpeg ? "jpeg" : "rgb565";
    data["width"] = frame.width; data["height"] = frame.height;
    data["bytes"] = frame.size; data["sensor_pid"] = frame.sensor_pid;
    data["crc32"] = pageCrc32(std::string_view(reinterpret_cast<const char*>(frame.bytes), frame.size));
    if (frame.format == CameraFormat::Rgb565) {
      data["byte_order"] = "big";
      data["stride_bytes"] = frame.width * 2;
    }
    last_seen_ms_ += hardware_.monotonicMs() - started;
    return;
  }
  if (op != "camera.read") return fail(response, "UNSUPPORTED_OPERATION", "Unknown camera operation");
  if (args.size() != 2 || !uint32(args["frame_id"]) || !uint32(args["offset"]))
    return fail(response, "INVALID_ARGUMENT", "Read needs frame_id and offset");
  const size_t offset = args["offset"].as<uint32_t>();
  if (!camera_frame_.bytes || args["frame_id"].as<uint32_t>() != camera_frame_id_)
    return fail(response, "CAMERA_FRAME_UNAVAILABLE", "This frame is no longer held in the session");
  if (offset >= camera_frame_.size) return fail(response, "INVALID_ARGUMENT", "Offset exceeds frame");
  const auto count = std::min(kCameraChunk, camera_frame_.size - offset);
  const auto* bytes = reinterpret_cast<const char*>(camera_frame_.bytes) + offset;
  data["frame_id"] = camera_frame_id_; data["offset"] = offset; data["bytes"] = count;
  data["data"] = encodePageBase64(std::string(bytes, count));
}
}  // namespace ai_maker
