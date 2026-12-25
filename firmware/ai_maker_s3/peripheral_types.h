#pragma once
#include <array>
#include <cstdint>
#include <string>

namespace ai_maker {
enum class PeripheralKind { I2c, Spi, Uart, Encoder, Ir, Ws2812 };
constexpr size_t kPeripheralCount = 6;
constexpr size_t kMaxPeripheralBytes = 64;
constexpr size_t kMaxWs2812Pixels = 60;

struct IrFrame {
  const char* protocol = nullptr;
  uint16_t address = 0;
  uint16_t command = 0;
  bool repeat = false;
};

struct PeripheralSpec {
  std::array<int, 4> pins{{-1, -1, -1, -1}};
  int rate = 0;
  int mode = 0;
  int pixel_count = 0;
  int brightness = 0;
};

struct PeripheralTransfer {
  int address = 0;
  std::string transmit;
  int receive = 0;
};

enum class TransferResult { Ok, Busy, Failed };
}  // namespace ai_maker
