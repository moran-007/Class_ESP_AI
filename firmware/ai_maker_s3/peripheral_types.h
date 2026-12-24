#pragma once
#include <array>
#include <string>

namespace ai_maker {
enum class PeripheralKind { I2c, Spi, Uart, Encoder };
constexpr size_t kPeripheralCount = 4;
constexpr size_t kMaxPeripheralBytes = 64;

struct PeripheralSpec {
  std::array<int, 4> pins{{-1, -1, -1, -1}};
  int rate = 0;
  int mode = 0;
};

struct PeripheralTransfer {
  int address = 0;
  std::string transmit;
  int receive = 0;
};

enum class TransferResult { Ok, Busy, Failed };
}  // namespace ai_maker
