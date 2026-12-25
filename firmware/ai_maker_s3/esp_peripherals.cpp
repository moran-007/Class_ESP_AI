#include "esp_hardware.h"
#include <Wire.h>
#include <driver/uart.h>
#include <esp32-hal-periman.h>

namespace ai_maker {
namespace {
bool attached(int pin, peripheral_bus_type_t type) {
  return perimanGetPinBus(pin, type) != nullptr;
}
}  // namespace

bool EspHardware::startPeripheral(PeripheralKind kind, const PeripheralSpec& spec) {
  const auto& pins = spec.pins;
  switch (kind) {
    case PeripheralKind::I2c:
      // The pinned S3 camera SCCB driver uses I2C1. The teaching bus uses Wire on I2C0.
      Wire.setTimeOut(50);
      return Wire.begin(pins[0], pins[1], spec.rate) &&
             attached(pins[0], ESP32_BUS_TYPE_I2C_MASTER_SDA) && attached(pins[1], ESP32_BUS_TYPE_I2C_MASTER_SCL);
    case PeripheralKind::Spi:
      return configurePin(pins[3], PinMode::Output, HIGH) &&
             peripheral_spi_.begin(pins[0], pins[1], pins[2]) &&
             attached(pins[0], ESP32_BUS_TYPE_SPI_MASTER_SCK) && attached(pins[1], ESP32_BUS_TYPE_SPI_MASTER_MISO) &&
             attached(pins[2], ESP32_BUS_TYPE_SPI_MASTER_MOSI);
    case PeripheralKind::Uart:
      Serial1.setTxBufferSize(0);
      Serial1.begin(spec.rate, SERIAL_8N1, pins[1], pins[0]);
      return Serial1 && attached(pins[0], ESP32_BUS_TYPE_UART_TX) && attached(pins[1], ESP32_BUS_TYPE_UART_RX);
    case PeripheralKind::Encoder:
      return encoder_.begin(pins[0], pins[1], spec.rate);
    case PeripheralKind::Ir:
      return configurePin(pins[0], PinMode::Input, 0) && ir_receiver_.begin(pins[0]);
    case PeripheralKind::Ws2812:
      return ws2812_.begin(pins[0], spec.pixel_count, static_cast<uint8_t>(spec.brightness));
  }
  return false;
}

bool EspHardware::stopPeripheral(PeripheralKind kind, const PeripheralSpec& spec) {
  switch (kind) {
    case PeripheralKind::I2c:
      if (!Wire.end()) return false;
      break;
    case PeripheralKind::Spi:
      if (attached(spec.pins[3], ESP32_BUS_TYPE_GPIO)) writeDigital(spec.pins[3], HIGH);
      peripheral_spi_.end();
      break;
    case PeripheralKind::Uart:
      Serial1.end();
      break;
    case PeripheralKind::Encoder:
      if (!encoder_.end()) return false;
      break;
    case PeripheralKind::Ir:
      if (!ir_receiver_.end()) return false;
      break;
    case PeripheralKind::Ws2812:
      if (!ws2812_.end()) return false;
      break;
  }
  bool released = true;
  for (int pin : spec.pins)
    if (pin >= 0 && !configurePin(pin, PinMode::Input, 0)) released = false;
  return released;
}

TransferResult EspHardware::transferPeripheral(PeripheralKind kind, const PeripheralSpec& spec,
                                               const PeripheralTransfer& transfer, std::string& received) {
  const auto* bytes = reinterpret_cast<const uint8_t*>(transfer.transmit.data());
  const size_t length = transfer.transmit.size();
  switch (kind) {
    case PeripheralKind::I2c:
      if (length) {
        Wire.beginTransmission(static_cast<uint8_t>(transfer.address));
        const auto written = Wire.write(bytes, length);
        const auto status = Wire.endTransmission(written != length || transfer.receive == 0);
        if (written != length || status != 0) return TransferResult::Failed;
      }
      if (transfer.receive && Wire.requestFrom(static_cast<uint8_t>(transfer.address), static_cast<size_t>(transfer.receive), true) !=
          static_cast<size_t>(transfer.receive)) return TransferResult::Failed;
      for (int i = 0; i < transfer.receive; ++i) {
        const int byte = Wire.read();
        if (byte < 0) return TransferResult::Failed;
        received.push_back(static_cast<char>(byte));
      }
      return TransferResult::Ok;
    case PeripheralKind::Spi: {
      constexpr std::array<uint8_t, 4> modes{{SPI_MODE0, SPI_MODE1, SPI_MODE2, SPI_MODE3}};
      const int select_pin = spec.pins[3];
      peripheral_spi_.beginTransaction(SPISettings(spec.rate, MSBFIRST, modes[spec.mode]));
      const bool selected = writeDigital(select_pin, LOW);
      if (selected) {
        received.resize(length);
        peripheral_spi_.transferBytes(bytes, reinterpret_cast<uint8_t*>(&received[0]), length);
      }
      const bool deselected = writeDigital(select_pin, HIGH);
      peripheral_spi_.endTransaction();
      return selected && deselected ? TransferResult::Ok : TransferResult::Failed;
    }
    case PeripheralKind::Uart:
      if (length && Serial1.availableForWrite() < static_cast<int>(length)) return TransferResult::Busy;
      if (length && uart_tx_chars(UART_NUM_1, transfer.transmit.data(), length) != static_cast<int>(length))
        return TransferResult::Failed;
      for (int i = 0; i < transfer.receive; ++i) {
        const int byte = Serial1.read();
        if (byte < 0) break;
        received.push_back(static_cast<char>(byte));
      }
      return TransferResult::Ok;
    case PeripheralKind::Ws2812:
      return length == 3 * static_cast<size_t>(spec.pixel_count) && ws2812_.write(bytes, spec.pixel_count)
          ? TransferResult::Ok : TransferResult::Failed;
    case PeripheralKind::Encoder:
    case PeripheralKind::Ir:
      return TransferResult::Failed;
  }
  return TransferResult::Failed;
}
}  // namespace ai_maker
