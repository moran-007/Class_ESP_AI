#ifdef AI_MAKER_UNIFIED_BOARD
#include "esp_hardware.h"
#include "web_dashboard_html.h"
#include <WiFi.h>
#include <esp_timer.h>
#include <esp_wifi.h>
#include <lwip/sockets.h>
#include <cstring>
#include <utility>

namespace ai_maker {
namespace {
// Give still images and legacy RGB requests a chance to acquire the sensor
// between frames. The capture task checks the flag before taking the mutex.
class DashboardCameraAccess {
 public:
  DashboardCameraAccess(std::atomic<bool>& pending, std::mutex& camera)
      : pending_(pending), camera_(camera, std::defer_lock) {
    pending_.store(true);
    const auto deadline = millis() + 1500;
    while (!camera_.try_lock() && static_cast<int32_t>(millis() - deadline) < 0)
      vTaskDelay(pdMS_TO_TICKS(5));
  }
  ~DashboardCameraAccess() {
    if (camera_.owns_lock()) camera_.unlock();
    pending_.store(false);
  }
  bool acquired() const { return camera_.owns_lock(); }

 private:
  std::atomic<bool>& pending_;
  std::unique_lock<std::mutex> camera_;
};

esp_err_t reply(httpd_req_t* request, const char* status, const char* message) {
  httpd_resp_set_status(request, status);
  return httpd_resp_sendstr(request, message);
}

bool matchesToken(httpd_req_t* request, const std::string& expected) {
  constexpr char prefix[] = "Bearer ";
  char value[sizeof(prefix) + 64]{};
  if (expected.empty() ||
      httpd_req_get_hdr_value_len(request, "Authorization") != sizeof(prefix) - 1 + expected.size() ||
      httpd_req_get_hdr_value_str(request, "Authorization", value, sizeof(value)) != ESP_OK) return false;
  unsigned diff = 0;
  for (size_t i = 0; i + 1 < sizeof(prefix); ++i) diff |= value[i] ^ prefix[i];
  for (size_t i = 0; i < expected.size(); ++i) diff |= value[sizeof(prefix) - 1 + i] ^ expected[i];
  return diff == 0;
}
}  // namespace

std::string EspHardware::loadCameraConfig() {
  return storage_ready_ ? preferences_.getString("cam_wiring", "").c_str() : "";
}
bool EspHardware::saveCameraConfig(const std::string& value) {
  return storage_ready_ && preferences_.putString("cam_wiring", value.c_str()) == value.size();
}
uint16_t EspHardware::loadCameraSensorPid() {
  return storage_ready_ ? preferences_.getUShort("cam_sensor", 0) : 0;
}
bool EspHardware::saveCameraSensorPid(uint16_t pid) {
  return storage_ready_ && preferences_.putUShort("cam_sensor", pid) == sizeof(pid);
}
std::string EspHardware::loadDashboard() {
  return storage_ready_ ? preferences_.getString("web_dashboard", "").c_str() : "";
}
bool EspHardware::saveDashboard(const std::string& value) {
  return storage_ready_ && preferences_.putString("web_dashboard", value.c_str()) == value.size();
}
std::string EspHardware::loadDashboardAccess() {
  if (!storage_ready_) return R"({"enabled":false,"token":""})";
  return preferences_.getString("web_access", "").c_str();
}
bool EspHardware::saveDashboardAccess(const std::string& value) {
  return storage_ready_ && preferences_.putString("web_access", value.c_str()) == value.size();
}

const char* EspHardware::startDashboard(const std::string& local) {
  if (dashboard_http_ && !stopDashboard()) return "WEB_STOP_FAILED";
  in_addr address{};
  const auto mask = static_cast<uint32_t>(WiFi.subnetMask());
  if (!mask || inet_pton(AF_INET, local.c_str(), &address) != 1 ||
      address.s_addr != static_cast<uint32_t>(WiFi.localIP())) return "WEB_ADDRESS_INVALID";
  dashboard_host_ = local;
  dashboard_mask_ = mask;
  dashboard_network_ = address.s_addr & mask;
  dashboard_frame_id_ = 0;
  dashboard_camera_retry_ = false;
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.server_port = 80;
  config.ctrl_port = 8494;
  config.stack_size = 6144;
  config.max_uri_handlers = 9;
  config.max_open_sockets = 6;
  config.lru_purge_enable = true;
  config.max_resp_headers = 16;
  config.recv_wait_timeout = 2;
  config.send_wait_timeout = 6;
  if (httpd_start(&dashboard_http_, &config) != ESP_OK) return "WEB_SERVER_FAILED";

  for (const char* path : {"/", "/frame", "/preview", "/stream", "/photo", "/api/status", "/api/dashboard", "/api/program"}) {
    httpd_uri_t endpoint{};
    endpoint.uri = path;
    endpoint.user_ctx = this;
    const bool program = std::strcmp(path, "/api/program") == 0;
    if (!program) {
      endpoint.method = HTTP_GET;
      endpoint.handler = dashboardGet;
      if (httpd_register_uri_handler(dashboard_http_, &endpoint) != ESP_OK) {
        stopDashboard(); return "WEB_SERVER_FAILED";
      }
    }
    if (program || std::strcmp(path, "/api/dashboard") == 0) {
      endpoint.method = HTTP_POST;
      endpoint.handler = dashboardPost;
      if (httpd_register_uri_handler(dashboard_http_, &endpoint) != ESP_OK) {
        stopDashboard(); return "WEB_SERVER_FAILED";
      }
    }
  }
  return nullptr;
}

bool EspHardware::stopDashboard() {
  enableDashboardCamera(false);
  if (!drainDashboardViewers()) return false;
  if (dashboard_http_ && httpd_stop(dashboard_http_) != ESP_OK) return false;
  dashboard_http_ = nullptr;
  dashboard_host_.clear();
  std::lock_guard<std::mutex> access(dashboard_mutex_);
  dashboard_request_ = {};
  dashboard_token_.clear();
  dashboard_status_.clear();
  dashboard_layout_.clear();
  return true;
}

void EspHardware::enableDashboardCamera(bool enabled) {
  const bool was_enabled = dashboard_camera_.exchange(enabled);
  if (!enabled) {
    if (was_enabled) cancelDashboardCapture();
    return;
  }
  if (!was_enabled && camera_config_.expected_sensor_pid == kOv3660Pid) startDashboardCapture();
  if (dashboard_capture_requested_.load()) return;
  const auto last = dashboard_jpeg_used_ms_.load();
  if (!last || millis() - last < 6000) return;
  // Double-buffered preview keeps DMA running after the last request.
  std::unique_lock<std::mutex> access(camera_mutex_, std::try_to_lock);
  if (access.owns_lock() && dashboard_jpeg_used_ms_.load() == last && !releaseCameraInternal())
    dashboard_jpeg_used_ms_.store(millis());
}

void EspHardware::publishDashboard(const std::string& status, const std::string& layout, const std::string& token) {
  std::lock_guard<std::mutex> access(dashboard_mutex_);
  dashboard_status_ = status;
  dashboard_layout_ = layout;
  dashboard_token_ = token;
}

DashboardRequest EspHardware::readDashboardRequest() {
  std::lock_guard<std::mutex> access(dashboard_mutex_);
  return std::exchange(dashboard_request_, {});
}

bool EspHardware::dashboardAllowed(httpd_req_t* request, bool check_origin) const {
  char host[19]{};
  if (httpd_req_get_hdr_value_str(request, "Host", host, sizeof(host)) != ESP_OK ||
      (dashboard_host_ != host && dashboard_host_ + ":80" != host)) return false;
  if (check_origin && httpd_req_get_hdr_value_len(request, "Sec-Fetch-Site")) {
    char site[16]{};
    if (httpd_req_get_hdr_value_str(request, "Sec-Fetch-Site", site, sizeof(site)) != ESP_OK ||
        (std::strcmp(site, "same-origin") && std::strcmp(site, "none"))) return false;
  }
  if (check_origin && httpd_req_get_hdr_value_len(request, "Origin")) {
    char origin[26]{};
    const auto own = "http://" + dashboard_host_;
    if (httpd_req_get_hdr_value_str(request, "Origin", origin, sizeof(origin)) != ESP_OK ||
        (own != origin && own + ":80" != origin)) return false;
  }
  sockaddr_storage peer{};
  socklen_t length = sizeof(peer);
  if (getpeername(httpd_req_to_sockfd(request), reinterpret_cast<sockaddr*>(&peer), &length) != 0) return false;
  uint32_t address;
  if (peer.ss_family == AF_INET && length >= sizeof(sockaddr_in)) {
    address = reinterpret_cast<const sockaddr_in&>(peer).sin_addr.s_addr;
  } else if (peer.ss_family == AF_INET6 && length >= sizeof(sockaddr_in6)) {
    const auto& mapped = reinterpret_cast<const sockaddr_in6&>(peer).sin6_addr;
    if (!IN6_IS_ADDR_V4MAPPED(&mapped)) return false;
    std::memcpy(&address, &mapped.s6_addr[12], sizeof(address));
  } else return false;
  return dashboard_mask_ && (address & dashboard_mask_) == dashboard_network_;
}

const char* EspHardware::ensureDashboardCamera() {
  if (camera_initialized_) {
    if (camera_format_ == CameraFormat::Rgb565 &&
        (camera_size_ == FRAMESIZE_QVGA || camera_size_ == FRAMESIZE_QQVGA)) return nullptr;
    if (!releaseCameraInternal()) return "CAMERA_RELEASE_FAILED";
  }
  if (dashboard_camera_retry_ && millis() - dashboard_camera_retry_ms_ < 3000)
    return "CAMERA_RETRY_PENDING";
  // Keep the radio responsive while full RGB frames are being requested.
  esp_wifi_set_ps(WIFI_PS_NONE);
  int driver_error = 0;
  const char* error = initializeCamera(CameraFormat::Rgb565, driver_error, FRAMESIZE_QVGA, true);
  if (!dashboard_camera_.load()) {
    releaseCameraInternal();
    return "CAMERA_UNAVAILABLE";
  }
  if (error && error != kCameraSensorMismatch)
    error = initializeCamera(CameraFormat::Rgb565, driver_error, FRAMESIZE_QVGA);
  dashboard_camera_qvga_ = error == nullptr;
  if (error && error != kCameraSensorMismatch && dashboard_camera_.load())
    error = initializeCamera(CameraFormat::Rgb565, driver_error, FRAMESIZE_QQVGA, true);
  dashboard_camera_retry_ = error != nullptr;
  if (error) {
    releaseCameraInternal();
    dashboard_camera_retry_ms_ = millis();
  }
  return error;
}

const char* EspHardware::ensureDashboardJpegCamera() {
  if (camera_initialized_) {
    if (camera_format_ == CameraFormat::Jpeg && camera_size_ == FRAMESIZE_QVGA) {
      dashboard_jpeg_used_ms_.store(millis());
      return nullptr;
    }
    // A JPEG request should not interrupt a running RGB565 preview on a raw-only sensor.
    auto* sensor = esp_camera_sensor_get();
    const auto* info = sensor ? esp_camera_sensor_get_info(&sensor->id) : nullptr;
    if (info && !info->support_jpeg) return "CAMERA_FORMAT_UNSUPPORTED";
  }
  esp_wifi_set_ps(WIFI_PS_NONE);
  int driver_error = 0;
  const char* error = initializeCamera(CameraFormat::Jpeg, driver_error, FRAMESIZE_QVGA, false, kCameraClockHz, true);
  if (!error) dashboard_jpeg_used_ms_.store(millis());
  return error && !releaseCameraInternal() ? "CAMERA_RELEASE_FAILED" : error;
}

esp_err_t EspHardware::dashboardPhoto(httpd_req_t* request, const CameraPhotoSize& size, CameraFormat format) {
  const auto requested = esp_timer_get_time();
  const bool reconfigure = size.width > kCameraQvgaWidth;
  const bool jpeg = format == CameraFormat::Jpeg;
  constexpr std::array<framesize_t, kCameraPhotoSizes.size()> native_sizes{
      FRAMESIZE_QVGA, FRAMESIZE_VGA, FRAMESIZE_SVGA, FRAMESIZE_XGA, FRAMESIZE_UXGA, FRAMESIZE_QXGA};
  const auto mode = native_sizes[&size - kCameraPhotoSizes.data()];
  int driver_error = 0;
  const char* error = nullptr;
  if (reconfigure) {
    esp_wifi_set_ps(WIFI_PS_NONE);
    // The buffered DMA path detects short RGB565 frames before handing them back.
    error = initializeCamera(format, driver_error, mode, false, jpeg ? kCameraClockHz : 8000000);
  } else {
    error = jpeg ? ensureDashboardJpegCamera() : ensureDashboardCamera();
  }
  CameraFrame frame;
  if (!error && !dashboard_camera_.load()) error = "CAMERA_UNAVAILABLE";
  if (!error) error = takeFreshCameraFrame(frame, requested, jpeg ? 3 : 2);
  if (!error && !dashboard_camera_.load()) error = "CAMERA_UNAVAILABLE";
  if (!error && !cameraPhotoMatches(size, frame, format)) error = "CAMERA_PHOTO_SIZE_UNAVAILABLE";
  if (error) {
    returnCameraFrame();
    if ((reconfigure || jpeg) && !releaseCameraInternal()) error = "CAMERA_RELEASE_FAILED";
    return reply(request, "503 Service Unavailable", error);
  }
  const auto result = sendCameraHttpBody(request, frame, dashboard_frame_id_, true, true);
  returnCameraFrame();
  return !reconfigure || releaseCameraInternal() ? result : ESP_FAIL;
}

esp_err_t EspHardware::dashboardGet(httpd_req_t* request) {
  auto& board = *static_cast<EspHardware*>(request->user_ctx);
  const std::string_view uri(request->uri);
  const auto query_at = uri.find('?');
  const auto path = uri.substr(0, query_at);
  if (request->content_len || !board.dashboardAllowed(request, path != "/"))
    return reply(request, "403 Forbidden", "Access denied");
  const auto query = query_at == std::string_view::npos ? std::string_view{} : uri.substr(query_at + 1);
  if (path == "/preview" || path == "/stream") {
    const bool live = path == "/stream";
    const auto mode = cameraStreamMode(query);
    if (!mode || (!live && !query.empty()))
      return reply(request, "400 Bad Request", "Unsupported preview option");
    return board.openDashboardViewer(request, live, *mode);
  }
  if (path == "/photo") {
    constexpr std::string_view jpeg_suffix = "&format=jpeg";
    const bool jpeg = query.size() >= jpeg_suffix.size() &&
        query.substr(query.size() - jpeg_suffix.size()) == jpeg_suffix;
    const auto format = jpeg ? CameraFormat::Jpeg : CameraFormat::Rgb565;
    const auto selection = jpeg ? query.substr(0, query.size() - jpeg_suffix.size()) : query;
    const auto* size = cameraPhotoSize(selection, format);
    if (!size) return reply(request, "400 Bad Request", "Unsupported photo size");
    DashboardCameraAccess access(board.dashboard_direct_capture_, board.camera_mutex_);
    if (!access.acquired() || !board.dashboard_camera_.load())
      return reply(request, "503 Service Unavailable", "Camera unavailable");
    return board.dashboardPhoto(request, *size, format);
  }
  if (path == "/frame") {
    const bool fresh = query == "size=320x240&fresh=1";
    const bool high = fresh || query == "size=320x240";
    const bool jpeg = query == "format=jpeg";
    if (!high && query.substr(0, 5) == "size=" && query != "size=160x120")
      return reply(request, "400 Bad Request", "Unsupported camera size");
    if (!jpeg && query.substr(0, 7) == "format=" && query != "format=rgb565")
      return reply(request, "400 Bad Request", "Unsupported camera format");
    DashboardCameraAccess access(board.dashboard_direct_capture_, board.camera_mutex_);
    if (!access.acquired() || !board.dashboard_camera_.load())
      return reply(request, "503 Service Unavailable", "Camera unavailable");
    if (jpeg) {
      if (const char* error = board.ensureDashboardJpegCamera())
        return reply(request, "503 Service Unavailable", error);
      if (!board.dashboard_camera_.load())
        return reply(request, "503 Service Unavailable", "Camera unavailable");
      return board.sendCameraHttpFrame(request, board.dashboard_frame_id_, true, true);
    }
    if (const char* error = board.ensureDashboardCamera()) return reply(request, "503 Service Unavailable", error);
    if (!board.dashboard_camera_.load())
      return reply(request, "503 Service Unavailable", "Camera unavailable");
    if (high && !board.dashboard_camera_qvga_)
      return reply(request, "503 Service Unavailable", "CAMERA_QVGA_UNAVAILABLE");
    const auto result = board.sendCameraHttpFrame(request, board.dashboard_frame_id_, true, high,
                                                  !high && board.dashboard_camera_qvga_, fresh);
    board.dashboard_rgb_until_ms_.store(millis() + 1000);
    return result;
  }
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  httpd_resp_set_hdr(request, "X-Content-Type-Options", "nosniff");
  if (path == "/") {
    httpd_resp_set_type(request, "text/html; charset=utf-8");
    httpd_resp_set_hdr(request, "X-Frame-Options", "DENY");
    httpd_resp_set_hdr(request, "Content-Security-Policy",
        "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'");
    return httpd_resp_send(request, kDashboardPage, sizeof(kDashboardPage) - 1);
  }
  std::string body;
  {
    std::lock_guard<std::mutex> access(board.dashboard_mutex_);
    body = path == "/api/status" ? board.dashboard_status_ : board.dashboard_layout_;
  }
  if (body.empty()) return reply(request, "503 Service Unavailable", "Dashboard starting");
  httpd_resp_set_type(request, "application/json; charset=utf-8");
  return httpd_resp_send(request, body.data(), body.size());
}

esp_err_t EspHardware::dashboardPost(httpd_req_t* request) {
  auto& board = *static_cast<EspHardware*>(request->user_ctx);
  if (!board.dashboardAllowed(request, true)) return reply(request, "403 Forbidden", "Access denied");
  std::string token;
  {
    std::lock_guard<std::mutex> access(board.dashboard_mutex_);
    token = board.dashboard_token_;
  }
  if (!matchesToken(request, token)) return reply(request, "401 Unauthorized", "Editing is disabled or token is invalid");
  char type[32]{};
  if (httpd_req_get_hdr_value_str(request, "Content-Type", type, sizeof(type)) != ESP_OK ||
      std::strcmp(type, "application/json")) return reply(request, "415 Unsupported Media Type", "Expected JSON");
  if (!request->content_len || request->content_len > kDashboardBodyLimit)
    return reply(request, "400 Bad Request", "Invalid request length");
  std::string body(request->content_len, '\0');
  for (size_t offset = 0; offset < body.size();) {
    const int read = httpd_req_recv(request, &body[offset], body.size() - offset);
    if (read <= 0) return ESP_FAIL;
    offset += read;
  }
  JsonDocument doc;
  if (body.find('\0') != std::string::npos ||
      deserializeJson(doc, body, DeserializationOption::NestingLimit(4)) ||
      !doc.is<JsonObjectConst>()) return reply(request, "400 Bad Request", "Invalid JSON");
  DashboardAction action;
  if (std::strncmp(request->uri, "/api/dashboard", sizeof("/api/dashboard") - 1) == 0) {
    if (!validDashboard(doc.as<JsonObjectConst>())) return reply(request, "400 Bad Request", "Invalid layout");
    action = DashboardAction::Save;
    body.clear();
    serializeJson(doc, body);
  } else {
    if (doc.as<JsonObjectConst>().size() != 1 || (doc["action"] != "start" && doc["action"] != "stop"))
      return reply(request, "400 Bad Request", "Invalid Program action");
    action = doc["action"] == "start" ? DashboardAction::Start : DashboardAction::Stop;
    body.clear();
  }
  bool accepted = false;
  {
    std::lock_guard<std::mutex> access(board.dashboard_mutex_);
    if (token == board.dashboard_token_ && board.dashboard_request_.action == DashboardAction::None) {
      board.dashboard_request_ = {action, std::move(body), std::move(token)};
      accepted = true;
    }
  }
  if (!accepted) return reply(request, "409 Conflict", "Dashboard request busy");
  httpd_resp_set_type(request, "application/json");
  return reply(request, "202 Accepted", "{\"accepted\":true}");
}
}  // namespace ai_maker
#endif
