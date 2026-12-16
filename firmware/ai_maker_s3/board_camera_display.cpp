#ifdef AI_MAKER_UNIFIED_BOARD
#include "esp_hardware.h"

#include <WiFi.h>
#include <esp_heap_caps.h>
#include <esp_http_client.h>
#include <esp_rom_crc.h>
#include <esp_timer.h>
#include <esp_wifi.h>
#include <jpeg_decoder.h>
#include <lwip/inet.h>

#include <algorithm>
#include <cstring>
#include <limits>
#include <strings.h>

namespace ai_maker {
namespace {
constexpr int kRawWidth = 160;
constexpr int kRawHeight = 120;
constexpr size_t kRasterPixels = kCameraQvgaWidth * kCameraQvgaHeight;
constexpr int kNetworkTimeoutMs = 1500;
constexpr int kCameraStartupTimeoutMs = 6500;
constexpr int kCameraRequestRetryMs = 1800;
constexpr int64_t kBodyTimeoutUs = 3500000;

struct CameraHeaders {
  explicit CameraHeaders(bool jpeg) : jpeg(jpeg) {}
  bool jpeg;
  bool type_matches = false, format_matches = false, width_matches = false, height_matches = false;
  bool stride_matches = false, big_endian = false, crc_valid = false, live_matches = false;
  uint32_t crc = 0;
};

bool readDecimal(const char* text, uint32_t& value) {
  value = 0;
  if (!*text) return false;
  while (*text) {
    if (*text < '0' || *text > '9') return false;
    const unsigned digit = *text++ - '0';
    if (value > (std::numeric_limits<uint32_t>::max() - digit) / 10) return false;
    value = 10 * value + digit;
  }
  return true;
}

esp_err_t cameraHeaders(esp_http_client_event_t* event) {
  if (event->event_id != HTTP_EVENT_ON_HEADER) return ESP_OK;
  auto& headers = *static_cast<CameraHeaders*>(event->user_data);
  const auto* key = event->header_key;
  const auto* value = event->header_value;
  if (!key || !value) return ESP_OK;
  if (!strcasecmp(key, "Content-Type")) headers.type_matches = !strcmp(value, "application/octet-stream");
  else if (!strcasecmp(key, "X-Camera-Format")) headers.format_matches = !strcmp(value, headers.jpeg ? "jpeg" : "rgb565");
  else if (!strcasecmp(key, "X-Camera-Width")) headers.width_matches = !strcmp(value, headers.jpeg ? "320" : "160");
  else if (!strcasecmp(key, "X-Camera-Height")) headers.height_matches = !strcmp(value, headers.jpeg ? "240" : "120");
  else if (!strcasecmp(key, "X-Camera-Stride")) headers.stride_matches = !strcmp(value, "320");
  else if (!strcasecmp(key, "X-Camera-Byte-Order")) headers.big_endian = !strcmp(value, "big");
  else if (!strcasecmp(key, "X-Camera-Crc32")) headers.crc_valid = readDecimal(value, headers.crc);
  else if (!strcasecmp(key, "X-Camera-Stream")) headers.live_matches = !strcmp(value, kCameraStreamVersion);
  return ESP_OK;
}

bool cameraOnSubnet(const std::string& host) {
  const auto mask = static_cast<uint32_t>(WiFi.subnetMask());
  const auto local = static_cast<uint32_t>(WiFi.localIP());
  in_addr source{};
  if (!mask || !local || inet_pton(AF_INET, host.c_str(), &source) != 1) return false;
  const auto network = local & mask;
  return source.s_addr != local && source.s_addr != network && source.s_addr != (network | ~mask) &&
         (source.s_addr & mask) == network;
}

uint32_t bigEndian32(const uint8_t* bytes) {
  return (uint32_t{bytes[0]} << 24) | (uint32_t{bytes[1]} << 16) | (uint32_t{bytes[2]} << 8) | bytes[3];
}

// The HTTP client handles transfer chunk boundaries; a camera record can straddle several reads.
int readExact(esp_http_client_handle_t client, uint8_t* buffer, int length, int64_t deadline,
              const std::atomic<uint32_t>& generation, uint32_t expected) {
  int offset = 0;
  while (offset < length) {
    if (generation.load() != expected || esp_timer_get_time() >= deadline) return -1;
    const int count = esp_http_client_read(client, reinterpret_cast<char*>(buffer + offset),
                                          std::min(2048, length - offset));
    if (count == -ESP_ERR_HTTP_EAGAIN) continue;
    if (count < 0) return -1;
    if (!count) return offset;
    offset += count;
  }
  return offset;
}

bool decodeJpeg(uint8_t* payload, size_t bytes, int max_width, uint16_t* pixels, int& width, int& height) {
  if (!cameraPreviewJpegValid(payload, bytes)) return false;
  esp_jpeg_image_cfg_t config{};
  config.indata = payload;
  config.indata_size = bytes;
  config.outbuf = reinterpret_cast<uint8_t*>(pixels);
  config.outbuf_size = kRasterPixels * sizeof(uint16_t);
  config.out_format = JPEG_IMAGE_FORMAT_RGB565;
  config.flags.swap_color_bytes = 1;  // Emit the LCD's high-byte-first pixel data.
  const bool half = max_width <= kRawWidth;
  if (half) config.out_scale = JPEG_IMAGE_SCALE_1_2;
  esp_jpeg_image_output_t info{};
  if (esp_jpeg_decode(&config, &info) != ESP_OK) return false;
  width = half ? kRawWidth : static_cast<int>(kCameraQvgaWidth);
  height = half ? kRawHeight : static_cast<int>(kCameraQvgaHeight);
  return info.width == width && info.height == height && info.output_len == size_t{2} * width * height;
}

void fitRaster(uint16_t* pixels, int& width, int& height, int max_width, int max_height) {
  if (width <= max_width && height <= max_height) return;
  const int fitted_width = std::min(max_width, width * max_height / height);
  const int fitted_height = height * fitted_width / width;
  // Shrinking in place is safe in row order because the source index is always >= destination.
  for (int y = 0; y < fitted_height; ++y) {
    const int from_row = (y * height / fitted_height) * width;
    for (int x = 0; x < fitted_width; ++x)
      pixels[y * fitted_width + x] = pixels[from_row + x * width / fitted_width];
  }
  width = fitted_width;
  height = fitted_height;
}
}  // namespace

std::string EspHardware::loadCameraDisplay() {
  if (!storage_ready_) return {};
  if (preferences_.isKey("cam_display_v4")) return preferences_.getString("cam_display_v4", "").c_str();
  if (preferences_.isKey("cam_display_v3")) return preferences_.getString("cam_display_v3", "").c_str();
  const char* key = preferences_.isKey("cam_display_v2") ? "cam_display_v2" : "cam_display";
  return preferences_.getString(key, "").c_str();
}

bool EspHardware::saveCameraDisplay(const std::string& settings) {
  // Earlier receiver firmware continues to use its saved source if reinstalled.
  return storage_ready_ && preferences_.putString("cam_display_v4", settings.c_str()) == settings.size();
}

bool EspHardware::startCameraDisplay(const std::string& host, CameraFormat format, int width, int height,
                                     bool mirror_x) {
  if (!camera_display_decode_task_ &&
      xTaskCreate(cameraDisplayDecodeTask, "cam_tft_decode", 8192, this, 1,
                  &camera_display_decode_task_) != pdPASS) return false;
  if (!camera_display_task_ &&
      xTaskCreate(cameraDisplayTask, "cam_tft_rx", 8192, this, 1, &camera_display_task_) != pdPASS) return false;
  {
    const std::lock_guard<std::mutex> lock(camera_display_mutex_);
    camera_display_request_ = {host, format, width, height, mirror_x, ++camera_display_generation_};
    camera_display_feed_ = {};
    camera_display_packet_ = {};
    camera_display_ready_slot_ = -1;
    camera_display_pending_ = {};
  }
  // Own the radio setting on the same control thread that changes wireless roles.
  wifi_ps_type_t power_save;
  if (esp_wifi_get_ps(&power_save) == ESP_OK && power_save != WIFI_PS_NONE &&
      esp_wifi_set_ps(WIFI_PS_NONE) == ESP_OK) camera_display_previous_ps_ = power_save;
  xTaskNotifyGive(camera_display_task_);
  return true;
}

void EspHardware::stopCameraDisplay() {
  {
    const std::lock_guard<std::mutex> lock(camera_display_mutex_);
    ++camera_display_generation_;
    camera_display_request_ = {};
    camera_display_feed_ = {};
    camera_display_packet_ = {};
    camera_display_ready_slot_ = -1;
    camera_display_pending_ = {};
  }
  if (camera_display_task_) xTaskNotifyGive(camera_display_task_);
  if (camera_display_previous_ps_ != WIFI_PS_NONE) {
    if (!dashboard_camera_.load() && !wireless_.requiresAwakeRadio()) esp_wifi_set_ps(camera_display_previous_ps_);
    camera_display_previous_ps_ = WIFI_PS_NONE;
  }
}

CameraDisplayFrame EspHardware::takeCameraDisplayFrame() {
  const std::lock_guard<std::mutex> lock(camera_display_mutex_);
  if (camera_display_ready_slot_ < 0) return {};
  camera_display_drawing_slot_ = camera_display_ready_slot_;
  camera_display_ready_slot_ = -1;
  return camera_display_pending_;
}

void EspHardware::returnCameraDisplayFrame() {
  const std::lock_guard<std::mutex> lock(camera_display_mutex_);
  camera_display_drawing_slot_ = -1;
}

CameraDisplayFeed EspHardware::cameraDisplayFeed() const {
  const std::lock_guard<std::mutex> lock(camera_display_mutex_);
  return camera_display_feed_;
}

void EspHardware::cameraDisplayTask(void* opaque) {
  static_cast<EspHardware*>(opaque)->cameraDisplayLoop();
}

void EspHardware::cameraDisplayLoop() {
  uint32_t generation = 0;
  int64_t probe_stream_after = 0;
  for (;;) {
    CameraDisplayRequest request;
    bool buffers_ok = true;
    bool waiting_for_buffers = false;
    {
      const std::lock_guard<std::mutex> lock(camera_display_mutex_);
      request = camera_display_request_;
      if (request.host.empty()) {
        waiting_for_buffers = camera_display_decoding_slot_ >= 0 || camera_display_drawing_slot_ >= 0;
        if (!waiting_for_buffers) {
          for (auto*& payload : camera_display_payloads_) { heap_caps_free(payload); payload = nullptr; }
          for (auto*& raster : camera_display_pixels_) { heap_caps_free(raster); raster = nullptr; }
        }
      } else {
        constexpr uint32_t caps = MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
        for (auto*& payload : camera_display_payloads_) {
          if (!payload) payload = static_cast<uint8_t*>(heap_caps_malloc(kMaxCameraBytes, caps));
          buffers_ok &= payload != nullptr;
        }
        for (auto*& raster : camera_display_pixels_) {
          if (!raster) raster = static_cast<uint16_t*>(heap_caps_malloc(kRasterPixels * sizeof(uint16_t), caps));
          buffers_ok &= raster != nullptr;
        }
      }
    }
    if (request.host.empty()) {
      ulTaskNotifyTake(pdTRUE, waiting_for_buffers ? pdMS_TO_TICKS(10) : portMAX_DELAY);
      continue;
    }
    if (request.generation != generation) {
      generation = request.generation;
      probe_stream_after = 0;
    }

    int status = 0;
    const bool live = request.format == CameraFormat::Jpeg && esp_timer_get_time() >= probe_stream_after;
    const char* error = buffers_ok ? receiveCameraDisplay(request, live, status) : "CAMERA_DISPLAY_MEMORY";
    if (live && (status == 404 || status == 405 || status == 501) &&
        camera_display_generation_.load() == generation) {
      probe_stream_after = esp_timer_get_time() + 30000000;
      error = receiveCameraDisplay(request, false, status);
    }
    {
      const std::lock_guard<std::mutex> lock(camera_display_mutex_);
      if (camera_display_generation_.load() != request.generation) continue;
      camera_display_feed_.http_status = status;
      camera_display_feed_.error = error ? error : "";
      if (error) ++camera_display_feed_.errors;
    }
    ulTaskNotifyTake(pdTRUE, error ? pdMS_TO_TICKS(kCameraRequestRetryMs) : 1);
  }
}

int EspHardware::cameraDisplayReceiveSlot() {
  const std::lock_guard<std::mutex> lock(camera_display_mutex_);
  // One slot may be waiting for decode while a second is being read by the decoder.
  for (int slot = 0; slot < static_cast<int>(camera_display_payloads_.size()); ++slot)
    if (slot != camera_display_packet_.slot && slot != camera_display_decoding_slot_) return slot;
  return -1;
}

const char* EspHardware::receiveCameraDisplay(const CameraDisplayRequest& request, bool live, int& http_status) {
  if (!WiFi.isConnected()) return "CAMERA_DISPLAY_WIFI_OFFLINE";
  if (!cameraOnSubnet(request.host)) return "CAMERA_DISPLAY_HOST_OUTSIDE_SUBNET";
  const bool jpeg = request.format == CameraFormat::Jpeg;
  CameraHeaders headers(jpeg);
  esp_http_client_config_t config{};
  config.host = request.host.c_str();
  config.port = 80;
  config.path = live ? "/stream" : (jpeg ? "/preview" : "/frame");
  config.query = jpeg ? nullptr : "format=rgb565";
  config.transport_type = HTTP_TRANSPORT_OVER_TCP;
  config.timeout_ms = kNetworkTimeoutMs;
  config.buffer_size = 4096;
  config.disable_auto_redirect = true;
  config.event_handler = cameraHeaders;
  config.user_data = &headers;
  const auto client = esp_http_client_init(&config);
  if (!client) return "CAMERA_DISPLAY_HTTP_INIT";
  esp_http_client_set_header(client, "Connection", "close");

  const char* error = [&]() -> const char* {
    if (esp_http_client_open(client, 0) != ESP_OK) return "CAMERA_DISPLAY_CONNECT";
    esp_http_client_set_timeout_ms(client, kCameraStartupTimeoutMs);
    const int64_t length = esp_http_client_fetch_headers(client);
    esp_http_client_set_timeout_ms(client, kNetworkTimeoutMs);
    http_status = esp_http_client_get_status_code(client);
    if (length < 0) return "CAMERA_DISPLAY_HTTP_HEADERS";
    if (http_status != 200) return "CAMERA_DISPLAY_HTTP_STATUS";
    if (!headers.type_matches || !headers.format_matches || !headers.width_matches || !headers.height_matches ||
        (live && !headers.live_matches) || esp_http_client_is_chunked_response(client) != jpeg)
      return "CAMERA_DISPLAY_FORMAT";
    {
      const std::lock_guard<std::mutex> lock(camera_display_mutex_);
      if (camera_display_generation_.load() != request.generation) return "CAMERA_DISPLAY_CANCELLED";
      camera_display_feed_.http_status = http_status;
      camera_display_feed_.transport = live ? "jpeg_stream" : (jpeg ? "jpeg_batch" : "rgb565");
      camera_display_feed_.error = "";
    }

    auto deadline = esp_timer_get_time() + kBodyTimeoutUs;
    const auto read = [&](uint8_t* buffer, int bytes) {
      return readExact(client, buffer, bytes, deadline, camera_display_generation_, request.generation);
    };
    if (!jpeg) {
      if (!headers.stride_matches || !headers.big_endian || !headers.crc_valid ||
          length != static_cast<int64_t>(kCameraPreviewRgb565Bytes)) return "CAMERA_DISPLAY_FORMAT";
      const int slot = cameraDisplayReceiveSlot();
      if (slot < 0) return "CAMERA_DISPLAY_MEMORY";
      if (read(camera_display_payloads_[slot], length) != length || !esp_http_client_is_complete_data_received(client))
        return "CAMERA_DISPLAY_TRUNCATED";
      return queueCameraDisplay(request, slot, length, headers.crc);
    }

    const int header_size = live ? kCameraStreamRecordBytes : 8;
    uint32_t previous_sequence = 0;
    for (size_t frame = 0; live || frame < kCameraPreviewFrames; ++frame) {
      if (live) deadline = esp_timer_get_time() + kBodyTimeoutUs;
      uint8_t record[kCameraStreamRecordBytes]{};
      const int got = read(record, header_size);
      if (!got && frame && esp_http_client_is_complete_data_received(client)) return nullptr;
      if (got != header_size) return "CAMERA_DISPLAY_TRUNCATED";
      const auto bytes = bigEndian32(record);
      if (bytes < 4 || bytes > kMaxCameraBytes) return "CAMERA_DISPLAY_FRAME_SIZE";
      if (live) {
        const auto sequence = bigEndian32(record + 8);
        if (!sequence || (previous_sequence && static_cast<int32_t>(sequence - previous_sequence) <= 0))
          return "CAMERA_DISPLAY_SEQUENCE";
        previous_sequence = sequence;
      }
      const int slot = cameraDisplayReceiveSlot();
      if (slot < 0) return "CAMERA_DISPLAY_MEMORY";
      if (read(camera_display_payloads_[slot], bytes) != static_cast<int>(bytes)) return "CAMERA_DISPLAY_TRUNCATED";
      if (const char* frame_error = queueCameraDisplay(request, slot, bytes, bigEndian32(record + 4)))
        return frame_error;
    }
    uint8_t extra;
    if (read(&extra, 1) != 0 || !esp_http_client_is_complete_data_received(client))
      return "CAMERA_DISPLAY_BATCH_END";
    return nullptr;
  }();
  esp_http_client_cleanup(client);
  return error;
}

const char* EspHardware::queueCameraDisplay(const CameraDisplayRequest& request, int slot, size_t bytes,
                                            uint32_t crc) {
  if (esp_rom_crc32_le(0, camera_display_payloads_[slot], bytes) != crc) return "CAMERA_DISPLAY_CRC";
  {
    const std::lock_guard<std::mutex> lock(camera_display_mutex_);
    if (camera_display_generation_.load() != request.generation) return "CAMERA_DISPLAY_CANCELLED";
    ++camera_display_feed_.received;
    if (camera_display_packet_.slot >= 0) ++camera_display_feed_.dropped;
    camera_display_packet_ = {slot, bytes, crc};
  }
  xTaskNotifyGive(camera_display_decode_task_);
  return nullptr;
}

void EspHardware::cameraDisplayDecodeTask(void* context) {
  static_cast<EspHardware*>(context)->cameraDisplayDecodeLoop();
}

void EspHardware::cameraDisplayDecodeLoop() {
  for (;;) {
    CameraDisplayPacket packet;
    CameraDisplayRequest request;
    int raster_slot = 0;
    {
      const std::lock_guard<std::mutex> lock(camera_display_mutex_);
      packet = camera_display_packet_;
      if (packet.slot >= 0) {
        camera_display_packet_ = {};
        camera_display_decoding_slot_ = packet.slot;
        request = camera_display_request_;
        while (raster_slot == camera_display_ready_slot_ || raster_slot == camera_display_drawing_slot_) ++raster_slot;
      }
    }
    if (packet.slot < 0) {
      ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
      continue;
    }

    auto* payload = camera_display_payloads_[packet.slot];
    auto* pixels = camera_display_pixels_[raster_slot];
    int width = kRawWidth, height = kRawHeight;
    bool decoded = true;
    if (request.format == CameraFormat::Jpeg) {
      decoded = decodeJpeg(payload, packet.bytes, request.width, pixels, width, height);
    } else {
      std::memcpy(pixels, payload, packet.bytes);
    }
    if (decoded) {
      fitRaster(pixels, width, height, request.width, request.height);
      if (request.mirror_x)
        for (int y = 0; y < height; ++y) std::reverse(pixels + y * width, pixels + (y + 1) * width);
    }
    {
      const std::lock_guard<std::mutex> lock(camera_display_mutex_);
      camera_display_decoding_slot_ = -1;
      if (camera_display_generation_.load() != request.generation) continue;
      if (!decoded) {
        ++camera_display_feed_.errors;
        camera_display_feed_.error = "CAMERA_DISPLAY_JPEG";
        continue;
      }
      if (!std::strcmp(camera_display_feed_.error, "CAMERA_DISPLAY_JPEG")) camera_display_feed_.error = "";
      if (camera_display_ready_slot_ >= 0) ++camera_display_feed_.dropped;
      camera_display_pending_ = {pixels, width, height, packet.crc};
      camera_display_ready_slot_ = raster_slot;
    }
    taskYIELD();
  }
}
}  // namespace ai_maker
#endif