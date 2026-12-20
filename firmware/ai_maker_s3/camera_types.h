#pragma once

#include <cstddef>
#include <cstdint>
#include <array>
#include <optional>
#include <string_view>

namespace ai_maker {

#ifdef AI_MAKER_UNIFIED_BOARD
constexpr bool kUnifiedBoard = true;
#else
constexpr bool kUnifiedBoard = false;
#endif

#ifdef AI_MAKER_CAM_BOARD
constexpr bool kOnboardCamera = true;
#else
constexpr bool kOnboardCamera = false;
#endif

constexpr bool cameraPin(int pin) {
  return kOnboardCamera && ((pin >= 4 && pin <= 13) || (pin >= 15 && pin <= 18));
}

constexpr bool onboardSdPin(int pin) { return kOnboardCamera && pin >= 38 && pin <= 40; }

enum class CameraProfile { None, Onboard, External };
enum CameraSignal { Xclk, Pclk, Sda, Scl, Vsync, Href, D0, D1, D2, D3, D4, D5, D6, D7, Pwdn, Reset, CameraSignalCount };
using CameraPins = std::array<int, CameraSignalCount>;
constexpr CameraPins kDefaultCameraPins{{15, 13, 4, 5, 6, 7, 11, 9, 8, 10, 12, 18, 17, 16, -1, -1}};
constexpr uint16_t kOv3660Pid = 0x3660;
inline constexpr char kCameraSensorMismatch[] = "CAMERA_SENSOR_MISMATCH";
struct CameraConfig {
  CameraProfile profile = kOnboardCamera ? CameraProfile::Onboard : CameraProfile::None;
  CameraPins pins = kDefaultCameraPins;
  uint16_t expected_sensor_pid = 0;  // Zero accepts any sensor recognized by the driver.
};
constexpr size_t kMaxCameraBytes = 160 * 1024;
constexpr size_t kMaxCameraJpegPhotoBytes = 1024 * 1024;
constexpr size_t kCameraChunk = 768;
constexpr int kCameraClockHz = 10000000;

enum class CameraFormat { Auto, Jpeg, Rgb565 };
struct CameraFrame {
  const uint8_t* bytes = nullptr;
  size_t size = 0;
  size_t width = 0, height = 0;
  CameraFormat format = CameraFormat::Auto;
  unsigned sensor_pid = 0;
  int driver_error = 0;
};

constexpr size_t kCameraQvgaWidth = 320;
constexpr size_t kCameraQvgaHeight = 240;
constexpr size_t kCameraPreviewRgb565Bytes = 160 * 120 * 2;
constexpr size_t kCameraMaxRgbPhotoWidth = 1600;
constexpr size_t kCameraMaxRgbPhotoHeight = 1200;
constexpr size_t kCameraPreviewFrames = 6;
constexpr char kCameraStreamVersion[] = "latest-v1";
constexpr size_t kCameraStreamRecordBytes = 12;

struct CameraStreamMode {
  CameraFormat format = CameraFormat::Jpeg;
  bool qvga = true;

  constexpr size_t width() const { return qvga ? kCameraQvgaWidth : kCameraQvgaWidth / 2; }
  constexpr size_t height() const { return qvga ? kCameraQvgaHeight : kCameraQvgaHeight / 2; }
  constexpr bool operator==(const CameraStreamMode& other) const {
    return format == other.format && qvga == other.qvga;
  }
};

inline constexpr std::optional<CameraStreamMode> cameraStreamMode(std::string_view query) {
  if (query.empty()) return CameraStreamMode{};
  if (query == "format=rgb565" || query == "format=rgb565&size=160x120")
    return CameraStreamMode{CameraFormat::Rgb565, false};
  if (query == "format=rgb565&size=320x240")
    return CameraStreamMode{CameraFormat::Rgb565, true};
  return std::nullopt;
}

struct CameraPhotoSize {
  std::string_view selection;
  size_t width;
  size_t height;
  bool jpeg_only = false;
};

inline constexpr std::array<CameraPhotoSize, 6> kCameraPhotoSizes{{
    {"size=320x240", 320, 240},
    {"size=640x480", 640, 480},
    {"size=800x600", 800, 600},
    {"size=1024x768", 1024, 768},
    {"size=1600x1200", kCameraMaxRgbPhotoWidth, kCameraMaxRgbPhotoHeight},
    {"size=2048x1536", 2048, 1536, true},
}};

inline const CameraPhotoSize* cameraPhotoSize(std::string_view query, CameraFormat format = CameraFormat::Rgb565) {
  for (const auto& size : kCameraPhotoSizes)
    if (size.selection == query && (!size.jpeg_only || format == CameraFormat::Jpeg)) return &size;
  return nullptr;
}

inline bool cameraJpegDimensionsMatch(const CameraFrame& frame, size_t width, size_t height) {
  if (!frame.bytes || frame.size < 4 || frame.size > kMaxCameraJpegPhotoBytes ||
      frame.bytes[0] != 0xff || frame.bytes[1] != 0xd8) return false;
  size_t offset = 2;
  while (offset + 4 <= frame.size && frame.bytes[offset++] == 0xff) {
    while (offset < frame.size && frame.bytes[offset] == 0xff) ++offset;
    if (frame.size - offset < 3) return false;
    const auto marker = frame.bytes[offset++];
    if (marker == 0 || marker == 0xd8 || marker == 0xd9 || marker == 0xda) return false;
    const size_t length = (static_cast<size_t>(frame.bytes[offset]) << 8) | frame.bytes[offset + 1];
    if (length < 2 || length > frame.size - offset) return false;
    if (marker == 0xc0 || marker == 0xc1 || marker == 0xc2) {
      if (length < 8) return false;
      const size_t jpeg_height = (static_cast<size_t>(frame.bytes[offset + 3]) << 8) | frame.bytes[offset + 4];
      const size_t jpeg_width = (static_cast<size_t>(frame.bytes[offset + 5]) << 8) | frame.bytes[offset + 6];
      return jpeg_width == width && jpeg_height == height;
    }
    offset += length;
  }
  return false;
}

// The screen decoder accepts the camera's baseline single-scan JPEGs. Check
// the complete marker envelope before handing network bytes to the decoder.
inline bool cameraPreviewJpegValid(const uint8_t* data, size_t bytes) {
  if (bytes > kMaxCameraBytes || !cameraJpegDimensionsMatch({data, bytes}, kCameraQvgaWidth, kCameraQvgaHeight) ||
      data[bytes - 2] != 0xff || data[bytes - 1] != 0xd9) return false;
  const size_t end = bytes - 2;
  size_t offset = 2;
  bool baseline = false;
  while (offset < end) {
    // Match the ROM decoder's fixed marker prefix and two-byte length.
    if (end - offset < 4 || data[offset++] != 0xff) return false;
    const auto marker = data[offset++];
    const size_t length = (size_t{data[offset]} << 8) | data[offset + 1];
    if (length < 2 || length > end - offset) return false;
    if (marker == 0xc0) {
      if (baseline || length != 17 || data[offset + 2] != 8 || data[offset + 7] != 3) return false;
      baseline = true;
    } else if (marker == 0xda) {
      return baseline && length == 12 && data[offset + 2] == 3 &&
          data[offset + length - 3] == 0 && data[offset + length - 2] == 63 &&
          data[offset + length - 1] == 0 && length < end - offset;
    } else if (marker == 0xdd) {
      if (length != 4) return false;
    } else if (marker != 0xdb && marker != 0xc4 && marker != 0xfe &&
               (marker < 0xe0 || marker > 0xef)) {
      return false;
    }
    offset += length;
  }
  return false;
}

inline bool cameraPhotoMatches(const CameraPhotoSize& size, const CameraFrame& frame,
                               CameraFormat format = CameraFormat::Rgb565) {
  if (!frame.bytes || frame.format != format || frame.width != size.width || frame.height != size.height) return false;
  if (format == CameraFormat::Jpeg) return cameraJpegDimensionsMatch(frame, size.width, size.height);
  return !size.jpeg_only && frame.size == size.width * size.height * 2;
}

inline bool reduceCameraPreview(CameraFrame& frame, uint8_t* preview) {
  if (!preview || !frame.bytes || frame.format != CameraFormat::Rgb565 ||
      frame.width != kCameraQvgaWidth || frame.height != kCameraQvgaHeight ||
      frame.size != kCameraQvgaWidth * kCameraQvgaHeight * 2) return false;
  const auto* source = frame.bytes;
  for (size_t y = 0; y < kCameraQvgaHeight; y += 2) {
    const auto* row = source + y * kCameraQvgaWidth * 2;
    for (size_t x = 0; x < kCameraQvgaWidth; x += 2) {
      *preview++ = row[x * 2];
      *preview++ = row[x * 2 + 1];
    }
  }
  frame.bytes = preview - kCameraPreviewRgb565Bytes;
  frame.width = kCameraQvgaWidth / 2;
  frame.height = kCameraQvgaHeight / 2;
  frame.size = kCameraPreviewRgb565Bytes;
  return true;
}

}  // namespace ai_maker
