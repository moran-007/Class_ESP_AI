#include "device_core.h"
#include <cstring>

namespace ai_maker {
namespace {
constexpr uint32_t kDisplayRetryMs = 1500;
constexpr uint32_t kLiveDisplayExpiryMs = 1500;
constexpr int kLiveDisplayFooter = 40;

bool cameraAddress(const std::string& host) {
  size_t position = 0;
  for (int segment = 0; segment < 4; ++segment) {
    const size_t start = position;
    unsigned value = 0;
    while (position < host.size() && host[position] >= '0' && host[position] <= '9') {
      if (position - start == 3) return false;
      value = value * 10 + static_cast<unsigned>(host[position++] - '0');
    }
    const size_t digits = position - start;
    if (!digits || (digits > 1 && host[start] == '0') || value > 255 ||
        (segment == 0 && (value == 0 || value == 127 || value >= 224))) return false;
    if (segment < 3 && (position == host.size() || host[position++] != '.')) return false;
  }
  return position == host.size();
}

bool parseCameraDisplay(JsonObjectConst args, std::string& host, CameraFormat& format,
                        bool& mirror_x, uint32_t& spi_hz) {
  const auto mirror = args["mirror_x"];
  const auto clock = args["spi_hz"];
  const size_t expected_fields = 2u + !mirror.isUnbound() + !clock.isUnbound();
  if (args.size() != expected_fields ||
      !args["host"].is<const char*>() || !args["format"].is<const char*>()) return false;
  if (!mirror.isUnbound()) {
    if (!mirror.is<bool>()) return false;
    mirror_x = mirror.as<bool>();
  }
  if (!clock.isUnbound()) {
    if (!clock.is<uint32_t>() || clock.is<bool>()) return false;
    spi_hz = clock.as<uint32_t>();
    if (!isTftSpiClock(spi_hz)) return false;
  }
  host = args["host"].as<std::string>();
  const auto name = args["format"].as<std::string>();
  if (!host.empty() && !cameraAddress(host)) return false;
  if (name == "jpeg") format = CameraFormat::Jpeg;
  else if (name == "rgb565") format = CameraFormat::Rgb565;
  else return false;
  return true;
}

void fail(JsonDocument& response, const char* code, const char* message) {
  response["ok"] = false;
  response["code"] = code;
  response["message"] = message;
  response.remove("data");
}
}  // namespace

void DeviceCore::loadCameraDisplay() {
  const auto saved = hardware_.loadCameraDisplay();
  if (saved.empty()) return;
  JsonDocument doc;
  std::string host;
  CameraFormat format;
  bool mirror_x = false;
  uint32_t spi_hz = kTftSpiHz;
  if (saved.size() > 112 || deserializeJson(doc, saved) ||
      !parseCameraDisplay(doc.as<JsonObjectConst>(), host, format, mirror_x, spi_hz)) {
    camera_display_error_ = "CAMERA_DISPLAY_SETTINGS_INVALID";
    return;
  }
  camera_display_host_ = host;
  camera_display_format_ = format;
  camera_display_mirror_x_ = mirror_x;
  camera_display_spi_hz_ = spi_hz;
  if (!host.empty() && saved_display_.enabled) program_boot_pending_ = false;
}

uint32_t DeviceCore::effectiveCameraDisplaySpiHz() const {
  return supportedTftSpiHz(camera_display_spi_hz_, saved_display_.panel) ? camera_display_spi_hz_ : kTftSpiHz;
}

void DeviceCore::writeCameraDisplay(JsonObject data) const {
  const auto feed = hardware_.cameraDisplayFeed();
  const bool live = !live_display_host_.empty();
  const bool enabled = live || !camera_display_host_.empty();
  const bool paused = (!live && (voice_config_.enabled || !session_.empty())) ||
                      maintenance_ || storage_fault_ || program_context_active_ || program_boot_pending_ ||
                      reset_pending_;
  const char* error = *camera_display_error_ ? camera_display_error_ : feed.error;
  const char* state = "disabled";
  if (enabled) {
    if (paused) state = "paused";
    else if (!saved_display_.enabled) state = "screen_unconfigured";
    else if (wifi_ip_.empty() || !hardware_.wifiAvailable()) state = "waiting_wifi";
    else if (*error) state = "retrying";
    else state = (live ? camera_display_last_.width != 0 : camera_display_drawn_ != 0) ? "streaming" : "connecting";
  }
  data["enabled"] = enabled;
  data["active"] = camera_display_active_;
  data["state"] = state;
  data["host"] = live ? live_display_host_ : camera_display_host_;
  data["format"] = live || camera_display_format_ == CameraFormat::Jpeg ? "jpeg" : "rgb565";
  data["live"] = live;
  data["overlay_drawn"] = live_display_overlay_drawn_;
  data["mirror_x"] = camera_display_mirror_x_;
  data["received"] = feed.received;
  data["dropped"] = feed.dropped;
  data["errors"] = feed.errors;
  data["drawn"] = camera_display_drawn_;
  data["spi_hz"] = effectiveCameraDisplaySpiHz();
  data["draw_total_ms"] = camera_display_draw_total_ms_;
  data["width"] = camera_display_last_.width;
  data["height"] = camera_display_last_.height;
  data["last_crc32"] = camera_display_last_.crc32;
  data["http_status"] = feed.http_status;
  data["transport"] = feed.transport;
  data["error"] = error;
  data["physical_verified"] = false;
}

void DeviceCore::dispatchCameraDisplay(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!kUnifiedBoard) return fail(response, "UNSUPPORTED_CAPABILITY", "Camera display needs the unified firmware");
  if (op == "camera.display.status") {
    if (args.size()) return fail(response, "INVALID_ARGUMENT", "Status takes no arguments");
  } else {
    if (!live_display_host_.empty())
      return fail(response, "RESOURCE_CONFLICT", "Stop the live camera display before changing its saved settings");
    std::string host;
    CameraFormat format;
    bool mirror_x = camera_display_mirror_x_;
    uint32_t spi_hz = camera_display_spi_hz_;
    if (!parseCameraDisplay(args, host, format, mirror_x, spi_hz))
      return fail(response, "INVALID_ARGUMENT", "Expected IPv4 host or empty string, jpeg or rgb565, optional mirror_x and spi_hz");
    if (!host.empty() && !saved_display_.enabled)
      return fail(response, "RESOURCE_CONFLICT", "Save a TFT display mapping first");
    if (!args["spi_hz"].isUnbound() && !supportedTftSpiHz(spi_hz, saved_display_.panel))
      return fail(response, "INVALID_ARGUMENT", "This display does not support the requested SPI clock");
    if (storage_fault_) return fail(response, "STORAGE_ERROR", "Device storage is unavailable");
    JsonDocument config;
    config["host"] = host;
    config["format"] = format == CameraFormat::Jpeg ? "jpeg" : "rgb565";
    config["mirror_x"] = mirror_x;
    config["spi_hz"] = spi_hz;
    std::string settings;
    serializeJson(config, settings);
    if (!hardware_.saveCameraDisplay(settings))
      return fail(response, "STORAGE_ERROR", "Could not save camera display settings");
    camera_display_host_ = host;
    camera_display_format_ = format;
    camera_display_mirror_x_ = mirror_x;
    camera_display_spi_hz_ = spi_hz;
    camera_display_error_ = "";
  }
  writeCameraDisplay(response["data"].as<JsonObject>());
}

void DeviceCore::dispatchLiveDisplay(const std::string& op, JsonObjectConst args, JsonDocument& response,
                                     uint32_t now_ms) {
  if (!kUnifiedBoard) return fail(response, "UNSUPPORTED_CAPABILITY", "Live display needs the unified firmware");
  if (maintenance_) return fail(response, "MAINTENANCE_REQUIRED", "Exit maintenance before using the live display");
  auto data = response["data"].as<JsonObject>();
  if (op == "camera.display.live") {
    const auto host = args["host"].as<JsonString>();
    if (args.size() != 1 || !host.c_str() || std::strlen(host.c_str()) != host.size() ||
        !cameraAddress(std::string(host.c_str(), host.size())))
      return fail(response, "INVALID_ARGUMENT", "Expected CAM unicast IPv4");
    if (storage_fault_) return fail(response, "STORAGE_ERROR", "Device storage is unavailable");
    if (display_active_ || program_context_active_ || program_boot_pending_ || !live_display_host_.empty())
      return fail(response, "RESOURCE_CONFLICT", "Stop the current screen owner first");
    int width, height;
    displaySize(saved_display_, width, height);
    if (!width || height <= kLiveDisplayFooter)
      return fail(response, "RESOURCE_CONFLICT", "Save a TFT display mapping first");
    std::string error;
    if (displayConflict(saved_display_, error))
      return fail(response, "RESOURCE_CONFLICT", error.c_str());
    if (!hardware_.wifiAvailable() || wifi_ip_.empty())
      return fail(response, "WIFI_NOT_CONNECTED", "Connect the screen board to the CAM's Wi-Fi network");
    // Reserve the mapping for this session before the first frame can arrive.
    display_ = saved_display_;
    display_brightness_ = display_.brightness;
    live_display_host_.assign(host.c_str(), host.size());
    live_display_overlay_dirty_ = true;
    data["width"] = width;
    data["height"] = height;
    data["video_height"] = height - kLiveDisplayFooter;
  } else {
    if (live_display_host_.empty())
      return fail(response, "RESOURCE_CONFLICT", "Start the live camera display first");
    const auto lines = args["lines"].as<JsonArrayConst>();
    if (args.size() != 1 || lines.size() != 2)
      return fail(response, "INVALID_ARGUMENT", "Expected two UTF-8 text lines");
    std::array<std::string, 2> next;
    for (size_t index = 0; index < next.size(); ++index) {
      const auto line = lines[index].as<JsonString>();
      if (!line.c_str() || line.size() > 96 || std::strlen(line.c_str()) != line.size())
        return fail(response, "INVALID_ARGUMENT", "Each line must be valid UTF-8 up to 96 bytes");
      next[index].assign(line.c_str(), line.size());
      if (!next[index].empty() && (!validPageText(next[index]) || next[index].find('\n') != std::string::npos))
        return fail(response, "INVALID_ARGUMENT", "Each overlay entry is a single line");
    }
    if (next != live_display_lines_) {
      live_display_lines_ = std::move(next);
      live_display_overlay_dirty_ = true;
    }
    live_display_overlay_at_ = now_ms;
    live_display_overlay_valid_ = true;
  }
  data["state"] = "queued";
  data["physical_verified"] = false;
}

bool DeviceCore::drawLiveDisplayOverlay(int width, int top, uint32_t now_ms) {
  if (live_display_overlay_valid_ && now_ms - live_display_overlay_at_ >= kLiveDisplayExpiryMs) {
    live_display_overlay_valid_ = false;
    live_display_lines_ = {};
    live_display_overlay_dirty_ = true;
  }
  if (!live_display_overlay_dirty_) return true;
  if (!hardware_.rectDisplay(0, top, width, kLiveDisplayFooter, 0, true)) return false;
  for (size_t index = 0; index < live_display_lines_.size(); ++index) {
    if (!live_display_lines_[index].empty() &&
        !hardware_.textDisplay(6, top + 3 + static_cast<int>(index) * 17, live_display_lines_[index], 0xffff))
      return false;
  }
  live_display_overlay_dirty_ = false;
  ++live_display_overlay_drawn_;
  return true;
}

void DeviceCore::tickCameraDisplay(uint32_t now_ms) {
  const bool live = !live_display_host_.empty();
  if ((!live && (voice_config_.enabled || camera_display_host_.empty() || !session_.empty())) ||
      maintenance_ || storage_fault_ || program_context_active_ || program_boot_pending_) return;

  int width, height;
  displaySize(saved_display_, width, height);
  const int video_height = live ? height - kLiveDisplayFooter : height;
  if (!camera_display_active_) {
    if (!width || !height || !hardware_.wifiAvailable() || wifi_ip_.empty() ||
        (camera_display_attempt_ms_ && now_ms - camera_display_attempt_ms_ < kDisplayRetryMs)) return;
    camera_display_attempt_ms_ = now_ms ? now_ms : 1;
    if (!display_driver_ok_) {
      display_driver_ok_ = hardware_.releaseDisplay();
      if (!display_driver_ok_) {
        camera_display_error_ = "CAMERA_DISPLAY_RELEASE_FAILED";
        return;
      }
      display_active_ = false;
    }
    std::string error;
    if (display_active_ || displayConflict(saved_display_, error)) {
      camera_display_error_ = "CAMERA_DISPLAY_PIN_CONFLICT";
      return;
    }
    display_driver_ok_ = hardware_.beginDisplay(saved_display_);
    if (!display_driver_ok_) {
      camera_display_error_ = "CAMERA_DISPLAY_INIT_FAILED";
      return;
    }
    if (!hardware_.startCameraDisplay(live ? live_display_host_ : camera_display_host_,
                                      live ? CameraFormat::Jpeg : camera_display_format_, width, video_height,
                                      camera_display_mirror_x_)) {
      display_driver_ok_ = hardware_.releaseDisplay();
      camera_display_error_ = "CAMERA_DISPLAY_TASK_FAILED";
      return;
    }
    display_ = saved_display_;
    display_brightness_ = display_.brightness;
    display_active_ = camera_display_active_ = true;
    camera_display_drawn_ = 0;
    camera_display_draw_total_ms_ = 0;
    camera_display_last_ = {};
    camera_display_error_ = "";
  }

  const auto frame = hardware_.takeCameraDisplayFrame();
  if (!frame.pixels) {
    if (live && camera_display_last_.width && now_ms - live_display_frame_at_ >= kLiveDisplayExpiryMs &&
        hardware_.rectDisplay(0, 0, width, video_height, 0, true)) camera_display_last_ = {};
    if (live && !drawLiveDisplayOverlay(width, video_height, now_ms))
      camera_display_error_ = "CAMERA_DISPLAY_OVERLAY_FAILED";
    else if (live && std::strcmp(camera_display_error_, "CAMERA_DISPLAY_OVERLAY_FAILED") == 0)
      camera_display_error_ = "";
    return;
  }
  const uint32_t started_ms = hardware_.monotonicMs();
  const bool drawn = frame.width > 0 && frame.height > 0 && frame.width <= width && frame.height <= video_height &&
      hardware_.videoDisplay((width - frame.width) / 2, (video_height - frame.height) / 2,
                             frame.width, frame.height, frame.pixels, effectiveCameraDisplaySpiHz());
  const uint32_t draw_ms = hardware_.monotonicMs() - started_ms;
  hardware_.returnCameraDisplayFrame();
  if (drawn) {
    ++camera_display_drawn_;
    camera_display_draw_total_ms_ += draw_ms;
    camera_display_last_ = {nullptr, frame.width, frame.height, frame.crc32};
    if (live) live_display_frame_at_ = now_ms;
    camera_display_error_ = "";
  } else {
    camera_display_error_ = "CAMERA_DISPLAY_DRAW_FAILED";
  }
  if (live && !drawLiveDisplayOverlay(width, video_height, now_ms))
    camera_display_error_ = "CAMERA_DISPLAY_OVERLAY_FAILED";
}

}  // namespace ai_maker
