#pragma once

#include <cstdint>
#include <string_view>

namespace ai_maker {

constexpr uint32_t kTftSpiHz = 8000000;
constexpr uint32_t kTftFastSpiHz = 12000000;
constexpr uint32_t kTft15MhzSpiHz = 15000000;

inline bool isTftSpiClock(uint32_t spi_hz) {
  return spi_hz == kTftSpiHz || spi_hz == kTftFastSpiHz || spi_hz == kTft15MhzSpiHz;
}

inline bool supportedTftSpiHz(uint32_t spi_hz, std::string_view panel) {
  return spi_hz == kTftSpiHz ||
         (isTftSpiClock(spi_hz) && (panel == "st7789_240x320" || panel == "st7789_240x240"));
}

struct DisplaySpiBenchmark {
  uint32_t frames = 0, write_us = 0, actual_spi_hz = 0;
};

struct CameraDisplayFrame {
  uint16_t* pixels = nullptr;  // RGB565 in LCD wire byte order (high byte first).
  int width = 0;
  int height = 0;
  uint32_t crc32 = 0;
};

struct CameraDisplayFeed {
  uint32_t received = 0;
  uint32_t dropped = 0;
  uint32_t errors = 0;
  int http_status = 0;
  const char* error = "";
  const char* transport = "";
};

}  // namespace ai_maker