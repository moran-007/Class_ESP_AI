#if defined(AI_MAKER_CAM_BOARD) || defined(AI_MAKER_UNIFIED_BOARD)
#include "esp_hardware.h"
#include <driver/gpio.h>

namespace ai_maker {
namespace {
static_assert(OV3660_PID == kOv3660Pid);

esp_err_t init(CameraFormat format, const CameraPins& pins, framesize_t size,
               int xclk_hz, bool continuous_jpeg) {
  camera_config_t config{};
  config.pin_pwdn = pins[Pwdn]; config.pin_reset = pins[Reset];
  config.pin_xclk = pins[Xclk]; config.pin_pclk = pins[Pclk];
  config.pin_sccb_sda = pins[Sda]; config.pin_sccb_scl = pins[Scl];
  config.pin_vsync = pins[Vsync]; config.pin_href = pins[Href];
  config.pin_d0 = pins[D0]; config.pin_d1 = pins[D1]; config.pin_d2 = pins[D2]; config.pin_d3 = pins[D3];
  config.pin_d4 = pins[D4]; config.pin_d5 = pins[D5]; config.pin_d6 = pins[D6]; config.pin_d7 = pins[D7];
  config.xclk_freq_hz = xclk_hz;
  const bool jpeg = format == CameraFormat::Jpeg;
  config.pixel_format = jpeg ? PIXFORMAT_JPEG : PIXFORMAT_RGB565;
  config.frame_size = size;
  config.jpeg_quality = 14;
  config.fb_count = jpeg && continuous_jpeg ? 2 : 1;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.grab_mode = config.fb_count == 2 ? CAMERA_GRAB_LATEST : CAMERA_GRAB_WHEN_EMPTY;
  if (jpeg && size > FRAMESIZE_QVGA) config.jpeg_buffer_size = kMaxCameraJpegPhotoBytes;
  return esp_camera_init(&config);
}

bool unsupported(esp_err_t error) {
  return error == ESP_ERR_NOT_SUPPORTED || error == ESP_ERR_CAMERA_NOT_SUPPORTED ||
         error == ESP_ERR_CAMERA_FAILED_TO_SET_OUT_FORMAT;
}

bool setGc2145WideQvga(sensor_t& sensor) {
  // Read the whole 1600x1200 array, including the margins used by esp32-camera.
  // Sample one row/column in five to deliver 320x240.
  constexpr std::array<std::array<int, 2>, 23> registers{{
      {{0xfe, 0x00}}, {{0x90, 0x01}},
      {{0x09, 0x00}}, {{0x0a, 0x00}}, {{0x0b, 0x00}}, {{0x0c, 0x00}},
      {{0x0d, 0x04}}, {{0x0e, 0xb8}}, {{0x0f, 0x06}}, {{0x10, 0x50}},
      {{0x91, 0x00}}, {{0x92, 0x00}}, {{0x93, 0x00}}, {{0x94, 0x00}},
      {{0x99, 0x55}},
      {{0x9b, 0x00}}, {{0x9c, 0x00}}, {{0x9d, 0x00}}, {{0x9e, 0x00}},
      {{0x9f, 0x00}}, {{0xa0, 0x00}}, {{0xa1, 0x00}}, {{0xa2, 0x00}},
  }};
  if (!sensor.set_reg) return false;
  for (const auto& value : registers)
    if (sensor.set_reg(&sensor, value[0], 0xff, value[1]) != 0) return false;
  return true;
}
}  // namespace

void EspHardware::returnCameraFrame() {
  if (camera_buffer_) {
    esp_camera_fb_return(camera_buffer_);
    camera_buffer_ = nullptr;
  }
}

bool EspHardware::releaseCamera() {
#ifdef AI_MAKER_UNIFIED_BOARD
  std::lock_guard<std::mutex> access(camera_mutex_);
#endif
  return releaseCameraInternal();
}

bool EspHardware::releaseCameraInternal() {
  returnCameraFrame();
  if (camera_initialized_) {
    if (esp_camera_deinit() != ESP_OK && esp_camera_sensor_get() != nullptr) return false;
    camera_initialized_ = false;
  }
  camera_size_ = FRAMESIZE_INVALID;
#ifdef AI_MAKER_UNIFIED_BOARD
  dashboard_camera_qvga_ = false;
  dashboard_camera_wide_ = false;
  dashboard_jpeg_used_ms_.store(0);
#endif
  // The S3 camera uses LCD_CAM XCLK, which must stop when the sensor is idle.
  if (camera_clock_routed_) {
    for (const auto signal : {Xclk, Pwdn, Reset}) {
      const int pin = camera_config_.pins[signal];
      if (pin >= 0 && gpio_reset_pin(static_cast<gpio_num_t>(pin)) != ESP_OK) return false;
    }
    camera_clock_routed_ = false;
  }
  return true;
}

const char* EspHardware::captureCamera(CameraFormat format, CameraFrame& result) {
  if (const char* error = initializeCamera(format, result.driver_error)) return error;
  return takeCameraFrame(result);
}

const char* EspHardware::initializeCamera(CameraFormat format, int& driver_error,
                                         framesize_t size, bool wide, int xclk_hz, bool continuous_jpeg) {
  if (!releaseCameraInternal()) return "HARDWARE_ERROR";
  if (!psramFound()) return "CAMERA_PSRAM_UNAVAILABLE";
  const auto cancelled = [&]() {
#ifdef AI_MAKER_UNIFIED_BOARD
    return (wide || size != FRAMESIZE_QQVGA) && !dashboard_camera_.load();
#else
    return false;
#endif
  };
  if (cancelled()) return "CAMERA_UNAVAILABLE";
  CameraFormat actual = format == CameraFormat::Auto ? CameraFormat::Jpeg : format;
  auto actual_size = actual == CameraFormat::Jpeg && size == FRAMESIZE_QQVGA ? FRAMESIZE_QVGA : size;
  camera_clock_routed_ = true;
  auto status = init(actual, camera_config_.pins, actual_size, xclk_hz, continuous_jpeg);
  if (format == CameraFormat::Auto && unsupported(status)) {
    if (!releaseCameraInternal()) return "HARDWARE_ERROR";
    actual = CameraFormat::Rgb565;
    actual_size = size;
    camera_clock_routed_ = true;
    status = init(actual, camera_config_.pins, actual_size, xclk_hz, false);
  }
  if (status != ESP_OK) {
    driver_error = status;
    if (status == ESP_ERR_CAMERA_NOT_DETECTED || status == ESP_ERR_NOT_FOUND)
      return "CAMERA_SENSOR_NOT_FOUND";
    return unsupported(status) ? "CAMERA_FORMAT_UNSUPPORTED" : "CAMERA_INIT_FAILED";
  }
  camera_initialized_ = true;
  camera_format_ = actual;
  camera_size_ = actual_size;
  auto* sensor = esp_camera_sensor_get();
  const auto pid = sensor ? sensor->id.PID : 0;
  if (camera_config_.expected_sensor_pid && pid != camera_config_.expected_sensor_pid)
    return kCameraSensorMismatch;
  if (pid == GC2145_PID && wide && size == FRAMESIZE_QVGA && !setGc2145WideQvga(*sensor))
    return "CAMERA_WIDE_VIEW_UNAVAILABLE";
  // Exposure and white balance take several frames to settle after initialization.
  const int warmup_frames = pid == GC2145_PID ? 4 : (pid == OV3660_PID ? 3 : 0);
  for (int warmup = 0; warmup < warmup_frames; ++warmup) {
    if (cancelled()) return "CAMERA_UNAVAILABLE";
    auto* pending = esp_camera_fb_get();
    if (!pending) return "CAMERA_CAPTURE_FAILED";
    esp_camera_fb_return(pending);
  }
  if (actual == CameraFormat::Rgb565 && size != FRAMESIZE_QQVGA) {
    if (cancelled()) return "CAMERA_UNAVAILABLE";
    CameraFrame probe;
    const char* error = takeCameraFrame(probe);
    returnCameraFrame();
    if (error) return error;
    if (probe.width != resolution[size].width || probe.height != resolution[size].height)
      return "CAMERA_PHOTO_SIZE_UNAVAILABLE";
  }
#ifdef AI_MAKER_UNIFIED_BOARD
  dashboard_camera_wide_ = wide && size == FRAMESIZE_QVGA && pid == GC2145_PID;
#endif
  return nullptr;
}

const char* EspHardware::takeCameraFrame(CameraFrame& result) {
  camera_buffer_ = esp_camera_fb_get();
  if (!camera_buffer_) return "CAMERA_CAPTURE_FAILED";
  const auto& frame = *camera_buffer_;
  if (!frame.buf || !frame.len || !frame.width || !frame.height) return "CAMERA_FRAME_INVALID";
  if (camera_format_ == CameraFormat::Jpeg) {
    const size_t limit = camera_size_ > FRAMESIZE_QVGA ? kMaxCameraJpegPhotoBytes : kMaxCameraBytes;
    if (camera_size_ == FRAMESIZE_INVALID || frame.width > resolution[camera_size_].width ||
        frame.height > resolution[camera_size_].height || frame.len > limit ||
        frame.format != PIXFORMAT_JPEG || frame.len < 4 || frame.buf[0] != 0xff ||
        frame.buf[1] != 0xd8 || frame.buf[frame.len - 2] != 0xff || frame.buf[frame.len - 1] != 0xd9)
      return "CAMERA_FRAME_INVALID";
  } else if (frame.width > kCameraMaxRgbPhotoWidth || frame.height > kCameraMaxRgbPhotoHeight ||
             frame.format != PIXFORMAT_RGB565 || frame.len != frame.width * frame.height * 2) {
    return "CAMERA_FRAME_INVALID";
  }
  const auto* sensor = esp_camera_sensor_get();
  result = {frame.buf, frame.len, frame.width, frame.height, camera_format_, sensor ? unsigned(sensor->id.PID) : 0U};
  return nullptr;
}

int64_t EspHardware::cameraFrameTimeUs() const {
  const auto time = camera_buffer_->timestamp;
  return static_cast<int64_t>(time.tv_sec) * 1000000 + time.tv_usec;
}

const char* EspHardware::takeFreshCameraFrame(CameraFrame& frame, int64_t requested_us, unsigned attempts) {
  for (unsigned attempt = 0; attempt < attempts; ++attempt) {
#ifdef AI_MAKER_UNIFIED_BOARD
    if (!dashboard_camera_.load()) return "CAMERA_UNAVAILABLE";
#endif
    if (const char* error = takeCameraFrame(frame)) return error;
    if (cameraFrameTimeUs() >= requested_us) return nullptr;
    returnCameraFrame();
  }
  return "CAMERA_PHOTO_STALE";
}
}  // namespace ai_maker
#endif
