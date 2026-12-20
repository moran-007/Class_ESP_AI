#ifdef AI_MAKER_UNIFIED_BOARD
#include "esp_hardware.h"

#include <esp_heap_caps.h>
#include <esp_rom_crc.h>
#include <esp_timer.h>
#include <lwip/sockets.h>

#include <algorithm>
#include <cstring>
#include <memory>
#include <utility>

namespace ai_maker {
namespace {
constexpr int64_t kViewerStartUs = 5500000;
constexpr int64_t kViewerIdleUs = 4000000;
constexpr int64_t kViewerSendUs = 1500000;
constexpr int64_t kLegacyBatchUs = 1200000;
constexpr int64_t kMaxCachedAgeUs = 1000000;

esp_err_t unavailable(httpd_req_t* request, const char* cause) {
  httpd_resp_set_status(request, "503 Service Unavailable");
  return httpd_resp_sendstr(request, cause);
}
}  // namespace

bool EspHardware::startDashboardCapture() {
  const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
  if (dashboard_capture_requested_.load()) return true;
  return startDashboardCaptureLocked({});
}

bool EspHardware::startDashboardCaptureLocked(CameraStreamMode mode) {
  if (!dashboard_camera_.load()) return false;
  if (dashboard_capture_requested_.load() && dashboard_stream_mode_ == mode) return true;
  if (!dashboard_capture_task_ &&
      xTaskCreate(dashboardCaptureTask, "cam_capture", 6144, this, 2, &dashboard_capture_task_) != pdPASS)
    return false;
  resetDashboardStreamLocked();
  dashboard_stream_mode_ = mode;
  dashboard_capture_requested_.store(true);
  xTaskNotifyGive(dashboard_capture_task_);
  return true;
}

void EspHardware::resetDashboardStreamLocked() {
  dashboard_latest_size_ = 0;
  dashboard_stream_error_ = nullptr;
  ++dashboard_stream_epoch_;
}

void EspHardware::cancelDashboardCapture() {
  const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
  dashboard_capture_requested_.store(false);
  dashboard_rgb_until_ms_.store(0);
  resetDashboardStreamLocked();
  for (const auto& viewer : dashboard_viewers_)
    if (viewer.fd >= 0 && !viewer.closing) shutdown(viewer.fd, SHUT_RDWR);
  if (dashboard_capture_task_) xTaskNotifyGive(dashboard_capture_task_);
}

bool EspHardware::drainDashboardViewers() {
  const auto deadline = esp_timer_get_time() + 1500000;
  do {
    {
      const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
      if (std::none_of(dashboard_viewers_.begin(), dashboard_viewers_.end(),
                       [](const DashboardViewer& viewer) { return viewer.fd >= 0; })) return true;
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  } while (esp_timer_get_time() < deadline);
  return false;
}

void EspHardware::dashboardCaptureTask(void* context) {
  static_cast<EspHardware*>(context)->dashboardCaptureLoop();
}

void EspHardware::dashboardCaptureLoop() {
  for (;;) {
    uint32_t epoch;
    bool active;
    bool unsupported;
    CameraStreamMode mode;
    {
      const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
      active = dashboard_capture_requested_.load() && dashboard_camera_.load();
      epoch = dashboard_stream_epoch_;
      mode = dashboard_stream_mode_;
      unsupported = dashboard_stream_error_ &&
          (!std::strcmp(dashboard_stream_error_, "CAMERA_FORMAT_UNSUPPORTED") ||
           !std::strcmp(dashboard_stream_error_, kCameraSensorMismatch));
      if (!active) {
        heap_caps_free(std::exchange(dashboard_latest_frame_, nullptr));
        dashboard_latest_size_ = 0;
      }
    }
    if (!active || unsupported) {
      ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
      continue;
    }

    const bool jpeg = mode.format == CameraFormat::Jpeg;
    const auto rgb_until = dashboard_rgb_until_ms_.load();
    if (dashboard_direct_capture_.load() || (jpeg && rgb_until && static_cast<int32_t>(rgb_until - millis()) > 0)) {
      ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(10));
      continue;
    }

    const char* error = nullptr;
    {
      const std::unique_lock<std::mutex> camera(camera_mutex_, std::try_to_lock);
      if (camera.owns_lock() && !dashboard_direct_capture_.load() && dashboard_camera_.load()) {
        error = jpeg ? ensureDashboardJpegCamera() : ensureDashboardCamera();
        CameraFrame frame;
        if (!error && dashboard_camera_.load()) {
          error = takeCameraFrame(frame);
          if (!error && !mode.qvga && frame.width == kCameraQvgaWidth &&
              !reduceCameraPreview(frame, camera_buffer_->buf))
            error = "CAMERA_FRAME_INVALID";
          if (!error && (frame.width != mode.width() || frame.height != mode.height()))
            error = mode.qvga ? "CAMERA_QVGA_UNAVAILABLE" : "CAMERA_FRAME_INVALID";
          if (error && !releaseCameraInternal()) error = "CAMERA_RELEASE_FAILED";
        } else if (!error) {
          error = "CAMERA_STREAM_UNAVAILABLE";
        }
        {
          const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
          if (dashboard_stream_epoch_ == epoch && dashboard_camera_.load()) {
            if (!error && !dashboard_latest_frame_)
              dashboard_latest_frame_ = static_cast<uint8_t*>(
                  heap_caps_malloc(kMaxCameraBytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
            if (!error && !dashboard_latest_frame_) error = "CAMERA_STREAM_MEMORY";
            dashboard_stream_error_ = error;
            if (!error) {
              std::memcpy(dashboard_latest_frame_, frame.bytes, frame.size);
              dashboard_latest_size_ = frame.size;
              dashboard_latest_crc_ = esp_rom_crc32_le(0, frame.bytes, frame.size);
              dashboard_latest_us_ = esp_timer_get_time();
              if (++dashboard_latest_seq_ == 0) ++dashboard_latest_seq_;
            }
          }
        }
        returnCameraFrame();
      }
    }
    // Leave time for control calls between frames, and avoid rapid reopen on faults.
    ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(error ? 1000 : 2));
  }
}

esp_err_t EspHardware::openDashboardViewer(httpd_req_t* request, bool live, CameraStreamMode mode) {
  const char* error = [&]() -> const char* {
    const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
    if (!dashboard_camera_.load()) return "CAMERA_STREAM_UNAVAILABLE";
    const auto slot = std::find_if(dashboard_viewers_.begin(), dashboard_viewers_.end(),
                                   [](const DashboardViewer& viewer) { return viewer.fd < 0; });
    if (slot == dashboard_viewers_.end()) return "CAMERA_STREAM_BUSY";
    if (!(dashboard_stream_mode_ == mode) &&
        std::any_of(dashboard_viewers_.begin(), dashboard_viewers_.end(),
                    [](const DashboardViewer& viewer) { return viewer.fd >= 0 && !viewer.closing; }))
      return "CAMERA_STREAM_FORMAT_BUSY";
    slot->board = this;
    if (!slot->task &&
        xTaskCreate(dashboardViewerTask, "cam_stream_tx", 5120, &*slot, 2, &slot->task) != pdPASS)
      return "CAMERA_STREAM_MEMORY";
    if (!startDashboardCaptureLocked(mode)) return "CAMERA_STREAM_UNAVAILABLE";
    if (httpd_req_async_handler_begin(request, &slot->request) != ESP_OK) return "CAMERA_STREAM_MEMORY";
    slot->fd = httpd_req_to_sockfd(request);
    slot->epoch = dashboard_stream_epoch_;
    slot->live = live;
    xTaskNotifyGive(slot->task);
    return nullptr;
  }();
  return error ? unavailable(request, error) : ESP_OK;
}

void EspHardware::dashboardViewerTask(void* context) {
  auto& slot = *static_cast<DashboardViewer*>(context);
  auto& board = *slot.board;
  for (;;) {
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    httpd_req_t* request;
    int fd;
    uint32_t epoch;
    bool live;
    CameraStreamMode mode;
    {
      const std::lock_guard<std::mutex> lock(board.dashboard_stream_mutex_);
      request = slot.request;
      fd = slot.fd;
      epoch = slot.epoch;
      live = slot.live;
      mode = board.dashboard_stream_mode_;
    }
    const timeval timeout{1, 0};
    const bool configured = setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) == 0;
    const auto result = configured ? board.sendDashboardViewer(request, epoch, live, mode) : ESP_FAIL;
    {
      const std::lock_guard<std::mutex> lock(board.dashboard_stream_mutex_);
      slot.closing = true;
      if (live || result != ESP_OK) {
        shutdown(fd, SHUT_RDWR);
      } else {
        const timeval normal{6, 0};
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &normal, sizeof(normal));
      }
    }
    // The HTTP task may need to drain its control mailbox before completion can return.
    httpd_req_async_handler_complete(request);
    {
      const std::lock_guard<std::mutex> lock(board.dashboard_stream_mutex_);
      slot.request = nullptr;
      slot.fd = -1;
      slot.closing = false;
      if (board.dashboard_stream_mode_.format == CameraFormat::Rgb565 &&
          std::none_of(board.dashboard_viewers_.begin(), board.dashboard_viewers_.end(),
                       [](const DashboardViewer& viewer) { return viewer.fd >= 0; })) {
        board.dashboard_capture_requested_.store(false);
        board.resetDashboardStreamLocked();
        xTaskNotifyGive(board.dashboard_capture_task_);
      }
    }
  }
}

esp_err_t EspHardware::sendDashboardViewer(httpd_req_t* request, uint32_t epoch, bool live, CameraStreamMode mode) {
  std::unique_ptr<uint8_t, decltype(&heap_caps_free)> payload(
      static_cast<uint8_t*>(heap_caps_malloc(kMaxCameraBytes + kCameraStreamRecordBytes,
                                            MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)),
      &heap_caps_free);
  if (!payload) return unavailable(request, "CAMERA_STREAM_MEMORY");

  const size_t header_size = live ? kCameraStreamRecordBytes : 2 * sizeof(uint32_t);
  auto deadline = esp_timer_get_time() + kViewerStartUs;
  uint32_t sequence = 0;
  size_t sent = 0;
  while (live || sent < kCameraPreviewFrames) {
    size_t size = 0;
    uint32_t crc = 0;
    const char* error;
    {
      const std::lock_guard<std::mutex> lock(dashboard_stream_mutex_);
      if (dashboard_stream_epoch_ != epoch || !dashboard_camera_.load()) return ESP_FAIL;
      error = dashboard_stream_error_;
      if (dashboard_latest_size_ && dashboard_latest_seq_ != sequence &&
          esp_timer_get_time() - dashboard_latest_us_ < kMaxCachedAgeUs) {
        sequence = dashboard_latest_seq_;
        size = dashboard_latest_size_;
        crc = dashboard_latest_crc_;
        std::memcpy(payload.get() + header_size, dashboard_latest_frame_, size);
      }
    }
    if (!size) {
      if (esp_timer_get_time() >= deadline) break;
      if (!sent && error) return unavailable(request, error);
      vTaskDelay(pdMS_TO_TICKS(6));
      continue;
    }

    if (!sent) {
      httpd_resp_set_type(request, "application/octet-stream");
      httpd_resp_set_hdr(request, "Cache-Control", "no-store");
      httpd_resp_set_hdr(request, "X-Content-Type-Options", "nosniff");
      httpd_resp_set_hdr(request, "Cross-Origin-Resource-Policy", "same-origin");
      const bool jpeg = mode.format == CameraFormat::Jpeg;
      httpd_resp_set_hdr(request, "X-Camera-Format", jpeg ? "jpeg" : "rgb565");
      httpd_resp_set_hdr(request, "X-Camera-Width", mode.qvga ? "320" : "160");
      httpd_resp_set_hdr(request, "X-Camera-Height", mode.qvga ? "240" : "120");
      if (!jpeg) {
        httpd_resp_set_hdr(request, "X-Camera-Stride", mode.qvga ? "640" : "320");
        httpd_resp_set_hdr(request, "X-Camera-Byte-Order", "big");
      }
      if (live) {
        httpd_resp_set_hdr(request, "X-Camera-Stream", kCameraStreamVersion);
        httpd_resp_set_hdr(request, "Connection", "close");
      }
    }
    const auto started = esp_timer_get_time();
    const uint32_t fields[]{htonl(static_cast<uint32_t>(size)), htonl(crc), htonl(sequence)};
    static_assert(sizeof(fields) == kCameraStreamRecordBytes);
    std::memcpy(payload.get(), fields, header_size);
    const auto record_size = size + header_size;
    for (size_t offset = 0; offset < record_size;) {
      const auto bytes = std::min(record_size - offset, size_t{8192});
      if (esp_timer_get_time() - started >= kViewerSendUs ||
          httpd_resp_send_chunk(request, reinterpret_cast<const char*>(payload.get() + offset), bytes) != ESP_OK)
        return ESP_FAIL;
      offset += bytes;
    }
    if (esp_timer_get_time() - started >= kViewerSendUs) return ESP_FAIL;
    camera_web_frame_ms_.store(millis());
    if (live) deadline = esp_timer_get_time() + kViewerIdleUs;
    else if (!sent) deadline = started + kLegacyBatchUs;
    ++sent;
    if (!live && esp_timer_get_time() >= deadline) break;
  }
  return sent ? httpd_resp_send_chunk(request, nullptr, 0) :
                unavailable(request, "CAMERA_STREAM_START_TIMEOUT");
}
}  // namespace ai_maker
#endif
