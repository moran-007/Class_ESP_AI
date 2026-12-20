#include "device_core.h"
#include <cstring>

namespace ai_maker {
namespace {
constexpr char kDefaultDashboard[] =
    R"({"title":"ESP32-S3","widgets":[{"type":"status","label":"设备状态"},{"type":"camera","label":"相机画面"},{"type":"program","label":"板端程序"}]})";

void fail(JsonDocument& reply, const char* code, const char* message) {
  reply["ok"] = false; reply["code"] = code; reply["message"] = message; reply.remove("data");
}

bool label(JsonVariantConst value, size_t limit) {
  if (!value.is<const char*>()) return false;
  const auto text = value.as<JsonString>();
  return text.size() && text.size() <= limit && std::strlen(text.c_str()) == text.size() &&
      validPageText(std::string(text.c_str(), text.size()));
}
}  // namespace

bool validDashboardToken(const std::string& token) {
  if (token.size() < 16 || token.size() > 64) return false;
  for (const char byte : token) {
    if (!(byte >= 'a' && byte <= 'z') && !(byte >= 'A' && byte <= 'Z') &&
        !(byte >= '0' && byte <= '9') && byte != '_' && byte != '-') return false;
  }
  return true;
}

bool validDashboard(JsonObjectConst value) {
  if (value.size() != 2 || !label(value["title"], 48) || !value["widgets"].is<JsonArrayConst>()) return false;
  const auto widgets = value["widgets"].as<JsonArrayConst>();
  if (widgets.size() < 1 || widgets.size() > 3) return false;
  unsigned used = 0;
  for (JsonObjectConst widget : widgets) {
    if (widget.size() != 2 || !label(widget["label"], 32) || !widget["type"].is<const char*>()) return false;
    const auto type = widget["type"];
    const unsigned bit = type == "status" ? 1 : type == "camera" ? 2 : type == "program" ? 4 : 0;
    if (!bit || (used & bit)) return false;
    used |= bit;
  }
  return true;
}

void DeviceCore::loadDashboard() {
  dashboard_layout_ = kDefaultDashboard;
  const auto layout = hardware_.loadDashboard();
  JsonDocument doc;
  if (!layout.empty() && layout.size() <= kDashboardBodyLimit && !deserializeJson(doc, layout) &&
      validDashboard(doc.as<JsonObjectConst>())) dashboard_layout_ = layout;
  const auto access = hardware_.loadDashboardAccess();
  if (access.empty()) return;
  doc.clear();
  if (access.size() > 192 || deserializeJson(doc, access) || !doc["enabled"].is<bool>() ||
      !doc["token"].is<const char*>() || doc.as<JsonObjectConst>().size() != 2) {
    dashboard_enabled_ = false;
    dashboard_error_ = "WEB_CONFIG_INVALID";
    return;
  }
  dashboard_enabled_ = doc["enabled"].as<bool>();
  const auto token = doc["token"].as<std::string>();
  if (validDashboardToken(token)) dashboard_token_ = token;
}

bool DeviceCore::saveDashboard(JsonObjectConst args) {
  std::string layout;
  serializeJson(args, layout);
  if (layout == dashboard_layout_) return true;
  if (!hardware_.saveDashboard(layout)) return false;
  dashboard_layout_ = std::move(layout);
  dashboard_published_.clear();
  return true;
}

void DeviceCore::dispatchDashboard(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!kUnifiedBoard) return fail(response, "UNSUPPORTED_CAPABILITY", "Use the unified N16R8 firmware");
  if (op == "web.dashboard.get" || op == "web.dashboard.set") {
    if (op == "web.dashboard.set") {
      if (!validDashboard(args)) return fail(response, "INVALID_ARGUMENT", "Invalid dashboard title or widgets");
      if (!saveDashboard(args)) return fail(response, "STORAGE_ERROR", "Could not save the dashboard");
    } else if (args.size()) return fail(response, "INVALID_ARGUMENT", "Dashboard query takes no arguments");
    JsonDocument doc;
    deserializeJson(doc, dashboard_layout_);
    response["data"].set(doc.as<JsonVariantConst>());
    return;
  }
  if (op == "web.configure") {
    const bool token_field = !args["token"].isUnbound();
    if (!args["enabled"].is<bool>() || args.size() != (token_field ? 2U : 1U) ||
        (token_field && !args["token"].is<const char*>()))
      return fail(response, "INVALID_ARGUMENT", "Configure requires enabled and an optional edit token");
    const bool enabled = args["enabled"].as<bool>();
    const auto token = token_field ? args["token"].as<std::string>() : dashboard_token_;
    if (!token.empty() && !validDashboardToken(token))
      return fail(response, "INVALID_ARGUMENT", "Edit token must have 16-64 ASCII letters, digits, hyphens or underscores");
    if (enabled != dashboard_enabled_ || token != dashboard_token_ || dashboard_error_ == "WEB_CONFIG_INVALID") {
      JsonDocument doc;
      doc["enabled"] = enabled; doc["token"] = token;
      std::string access;
      serializeJson(doc, access);
      if (!hardware_.saveDashboardAccess(access)) return fail(response, "STORAGE_ERROR", "Could not save web settings");
      dashboard_enabled_ = enabled; dashboard_token_ = token;
      dashboard_error_.clear(); dashboard_published_.clear();
    }
  } else if (args.size()) return fail(response, "INVALID_ARGUMENT", "Status takes no arguments");
  auto data = response["data"].as<JsonObject>();
  data["enabled"] = dashboard_enabled_; data["active"] = dashboard_active_;
  data["ip"] = wifi_ip_; data["port"] = 80;
  data["editable"] = !dashboard_token_.empty(); data["error"] = dashboard_error_;
}

void DeviceCore::tickDashboard(uint32_t now_ms) {
  const bool online = dashboard_enabled_ && hardware_.wifiAvailable() && !wifi_ip_.empty();
  if (!online && session_.empty()) updateCameraWebLed(false, now_ms);
  if (dashboard_active_ && (!online || dashboard_ip_ != wifi_ip_)) {
    hardware_.enableDashboardCamera(false);
    if (!hardware_.stopDashboard()) { dashboard_error_ = "WEB_STOP_FAILED"; return; }
    dashboard_active_ = false;
    dashboard_ip_.clear();
    dashboard_published_.clear();
    if (session_.empty() && !releaseCameraDevice()) dashboard_error_ = "HARDWARE_ERROR";
  }
  if (online && !dashboard_active_ && (!dashboard_attempt_ms_ || now_ms - dashboard_attempt_ms_ >= 3000)) {
    dashboard_attempt_ms_ = now_ms ? now_ms : 1;
    const auto* error = hardware_.startDashboard(wifi_ip_);
    dashboard_error_ = error ? error : "";
    dashboard_active_ = !error;
    if (dashboard_active_) dashboard_ip_ = wifi_ip_;
  }
  if (!dashboard_active_) return;
  const bool standalone = session_.empty() && !maintenance_ && !storage_fault_ && !reset_pending_;
  const bool camera = cameraEnabled() && camera_web_enabled_ && standalone && !camera_wifi_active_ &&
      !programCameraTestPending();
  hardware_.enableDashboardCamera(camera);
  if (session_.empty()) updateCameraWebLed(camera, now_ms);

  const auto request = hardware_.readDashboardRequest();
  if (request.action != DashboardAction::None) {
    if (!standalone || dashboard_token_.empty() || request.authorization != dashboard_token_) {
      dashboard_result_ = "RESOURCE_CONFLICT";
    } else if (request.action == DashboardAction::Save) {
      JsonDocument doc;
      const bool valid = request.body.size() <= kDashboardBodyLimit && !deserializeJson(doc, request.body) &&
          validDashboard(doc.as<JsonObjectConst>());
      dashboard_result_ = !valid ? "INVALID_ARGUMENT" : saveDashboard(doc.as<JsonObjectConst>()) ? "DASHBOARD_SAVED" : "STORAGE_ERROR";
    } else {
      const bool start = request.action == DashboardAction::Start;
      JsonDocument args, reply;
      reply["ok"] = true;
      reply["data"].to<JsonObject>();
      dispatchProgram(start ? "program.start" : "program.stop", args.to<JsonObject>(), reply, now_ms);
      dashboard_result_ = reply["ok"] == true ? (start ? "PROGRAM_STARTED" : "PROGRAM_STOPPED") :
          reply["code"].as<std::string>();
    }
    dashboard_published_.clear();
  }
  if (!dashboard_published_.empty() && now_ms - dashboard_publish_ms_ < 200) return;
  dashboard_publish_ms_ = now_ms;
  JsonDocument snapshot;
  snapshot["firmware"] = kUnifiedFirmwareVersion;
  snapshot["board"] = onboardCamera() ? "n16r8-cam" : "n16r8";
  snapshot["ip"] = wifi_ip_; snapshot["camera"] = cameraEnabled();
  snapshot["camera_available"] = camera; snapshot["program_saved"] = !program_.canonical.empty();
  if (cameraEnabled())
    snapshot["camera_preview_default"] = camera_config_.expected_sensor_pid == kOv3660Pid ? "jpeg" : "rgb565";
  if (cameraEnabled() && camera_config_.expected_sensor_pid == kOv3660Pid)
    snapshot["camera_jpeg_photo_max"] = "2048x1536";
  snapshot["program_running"] = program_running_; snapshot["editable"] = !dashboard_token_.empty();
  if (!camera_display_host_.empty() || !live_display_host_.empty())
    writeCameraDisplay(snapshot["camera_display"].to<JsonObject>());
  snapshot["program_action_result"] = dashboard_result_;
  if (!camera_config_error_.empty()) snapshot["camera_config_error"] = camera_config_error_;
  std::string status;
  serializeJson(snapshot, status);
  if (status != dashboard_published_) {
    hardware_.publishDashboard(status, dashboard_layout_, dashboard_token_);
    dashboard_published_ = std::move(status);
  }
}
}  // namespace ai_maker
