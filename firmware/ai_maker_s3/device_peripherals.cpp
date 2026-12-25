#include "device_core.h"
#include <algorithm>

namespace ai_maker {
namespace {
constexpr std::array<const char*, kPeripheralCount> kNames{{"i2c", "spi", "uart", "encoder", "ir", "ws2812"}};
constexpr size_t indexOf(PeripheralKind kind) { return static_cast<size_t>(kind); }

bool number(JsonVariantConst input, int low, int high) {
  return input.is<int>() && !input.is<bool>() && input.as<int>() >= low && input.as<int>() <= high;
}

bool configureSpec(PeripheralKind kind, JsonObjectConst args, PeripheralSpec& spec) {
  std::array<const char*, 4> names{};
  size_t pin_count = 2;
  size_t argument_count = 3;
  switch (kind) {
    case PeripheralKind::I2c: names = {{"sda", "scl"}}; break;
    case PeripheralKind::Spi: names = {{"sck", "miso", "mosi", "cs"}}; pin_count = 4; argument_count = 6; break;
    case PeripheralKind::Uart: names = {{"tx", "rx"}}; break;
    case PeripheralKind::Encoder: names = {{"a", "b"}}; break;
    case PeripheralKind::Ir: names = {{"pin"}}; pin_count = 1; argument_count = 1; break;
    case PeripheralKind::Ws2812: names = {{"pin"}}; pin_count = 1; break;
  }
  if (args.size() != argument_count) return false;
  for (size_t i = 0; i < pin_count; ++i) {
    const auto value = args[names[i]];
    if (!number(value, 0, 48)) return false;
    const int pin = value.as<int>();
    if (!DeviceCore::validPin(pin) || DeviceCore::reservedPin(pin) ||
        std::find(spec.pins.begin(), spec.pins.end(), pin) != spec.pins.end()) return false;
    spec.pins[i] = pin;
  }
  switch (kind) {
    case PeripheralKind::Encoder:
      if (!number(args["filter_ns"], 0, 10000)) return false;
      spec.rate = args["filter_ns"].as<int>(); return true;
    case PeripheralKind::Uart:
      if (!number(args["baudrate"], 9600, 1000000)) return false;
      spec.rate = args["baudrate"].as<int>(); return true;
    case PeripheralKind::I2c:
      if (!number(args["frequency"], 10000, 400000)) return false;
      spec.rate = args["frequency"].as<int>(); return true;
    case PeripheralKind::Spi:
      if (!number(args["frequency"], 10000, 8000000) || !number(args["mode"], 0, 3)) return false;
      spec.rate = args["frequency"].as<int>(); spec.mode = args["mode"].as<int>(); return true;
    case PeripheralKind::Ir: return true;
    case PeripheralKind::Ws2812:
      if (!number(args["count"], 1, kMaxWs2812Pixels) || !number(args["brightness"], 0, 255)) return false;
      spec.pixel_count = args["count"]; spec.brightness = args["brightness"]; return true;
  }
  return false;
}

bool parseBytes(JsonVariantConst value, std::string& bytes, size_t maximum = kMaxPeripheralBytes) {
  if (!value.is<JsonArrayConst>()) return false;
  const auto array = value.as<JsonArrayConst>();
  if (array.size() > maximum) return false;
  for (const auto byte : array) {
    if (!number(byte, 0, 255)) return false;
    bytes.push_back(static_cast<char>(byte.as<int>()));
  }
  return true;
}

bool parseTransfer(PeripheralKind kind, const std::string& action, JsonObjectConst args, PeripheralTransfer& transfer) {
  if (kind == PeripheralKind::Uart && action == "read") {
    if (args.size() != 1 || !number(args["read"], 1, kMaxPeripheralBytes)) return false;
    transfer.receive = args["read"].as<int>(); return true;
  }
  if (action != (kind == PeripheralKind::Uart ? "write" : "transfer") || !parseBytes(args["tx"], transfer.transmit)) return false;
  if (kind == PeripheralKind::I2c) {
    if (args.size() != 3 || !number(args["address"], 0x08, 0x77) || !number(args["read"], 0, kMaxPeripheralBytes)) return false;
    transfer.address = args["address"].as<int>(); transfer.receive = args["read"].as<int>();
    return transfer.receive || !transfer.transmit.empty();
  }
  if (args.size() != 1 || transfer.transmit.empty()) return false;
  if (kind == PeripheralKind::Spi) transfer.receive = static_cast<int>(transfer.transmit.size());
  return true;
}
}  // namespace

void DeviceCore::writePeripheralCapabilities(JsonObject target) const {
  for (const char* name : kNames) target[name] = hardware_.peripheralsAvailable();
}

const char* DeviceCore::peripheralForPin(int pin) const {
  if (pin < 0) return nullptr;
  for (size_t i = 0; i < peripherals_.size(); ++i) {
    const auto& state = peripherals_[i];
    if (state.claimed && std::find(state.spec.pins.begin(), state.spec.pins.end(), pin) != state.spec.pins.end())
      return kNames[i];
  }
  return motionForPin(pin);
}

bool DeviceCore::releasePeripheral(PeripheralKind kind) {
  auto& state = peripherals_[indexOf(kind)];
  if (!state.claimed) return true;
  state.ready = false;
  if (!hardware_.stopPeripheral(kind, state.spec)) return false;
  state = {};
  return true;
}

bool DeviceCore::releasePeripherals() {
  bool released = true;
  for (size_t i = 0; i < peripherals_.size(); ++i)
    if (!releasePeripheral(static_cast<PeripheralKind>(i))) released = false;
  return released;
}

bool DeviceCore::dispatchPeripheral(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  const auto dot = op.find('.');
  if (dot == std::string::npos) return false;
  const auto prefix = op.substr(0, dot);
  const auto found = std::find(kNames.begin(), kNames.end(), prefix);
  if (found == kNames.end()) return false;
  const auto kind = static_cast<PeripheralKind>(found - kNames.begin());
  const auto action = op.substr(dot + 1);
  const auto reject = [&](const char* code, const std::string& message) {
    response["ok"] = false; response["code"] = code; response["message"] = message; response.remove("data");
    return true;
  };
  if (!hardware_.peripheralsAvailable()) return reject("UNSUPPORTED_CAPABILITY", "Peripheral is unavailable");
  auto& state = peripherals_[indexOf(kind)];
  auto data = response["data"].as<JsonObject>();
  if (action == "release") {
    if (args.size()) return reject("INVALID_ARGUMENT", "release takes no arguments");
    if (!releasePeripheral(kind)) return reject("HARDWARE_ERROR", "Cleanup failed; GPIO ownership retained");
    data["released"] = true; return true;
  }
  if (maintenance_) return reject("MAINTENANCE_REQUIRED", "Hardware operations are disabled in maintenance");
  if (action == "setup") {
    PeripheralSpec spec;
    if (!configureSpec(kind, args, spec)) return reject("INVALID_ARGUMENT", "Invalid pins or peripheral parameters");
    if (state.claimed) return reject("RESOURCE_CONFLICT", "Release the current peripheral before setting it again");
    for (int pin : spec.pins) {
      if (pin < 0) continue;
      const auto owner = pinOwner(pin);
      if (!owner.empty()) return reject("RESOURCE_CONFLICT", "GPIO " + std::to_string(pin) + " is claimed by " + owner);
    }
    state = {spec, true, false};
    if (!hardware_.startPeripheral(kind, spec)) {
      const bool released = releasePeripheral(kind);
      return reject("HARDWARE_ERROR", released ? "Peripheral setup failed" : "Setup and cleanup failed; GPIO ownership retained");
    }
    state.ready = true;
    data["configured"] = true; data["physical_verified"] = false;
    return true;
  }
  if (!state.ready) return reject("INVALID_ARGUMENT", "Configure the peripheral before use; release after failed cleanup");
  if (kind == PeripheralKind::Encoder) {
    if (args.size() || (action != "read" && action != "clear")) return reject("INVALID_ARGUMENT", "Expected encoder.read or encoder.clear");
    int count;
    if (action == "read") {
      if (!hardware_.readEncoder(count)) return reject("HARDWARE_ERROR", "Encoder read failed");
      data["count"] = count;
    } else {
      if (!hardware_.clearEncoder()) return reject("HARDWARE_ERROR", "Encoder clear failed");
      data["cleared"] = true;
    }
    return true;
  }
  if (kind == PeripheralKind::Ir) {
    if (action != "read" || args.size()) return reject("INVALID_ARGUMENT", "Expected ir.read with no arguments");
    IrFrame frame;
    if (!hardware_.readIrFrame(frame)) data["frame"] = nullptr;
    else {
      auto found_frame = data["frame"].to<JsonObject>();
      found_frame["protocol"] = frame.protocol;
      found_frame["address"] = frame.address;
      found_frame["command"] = frame.command;
      found_frame["repeat"] = frame.repeat;
    }
    return true;
  }
  if (kind == PeripheralKind::Ws2812) {
    const size_t length = 3 * state.spec.pixel_count;
    const bool fill = action == "fill";
    const size_t expected = fill ? 3 : length;
    PeripheralTransfer transfer;
    if ((!fill && action != "write") || args.size() != 1 ||
        !parseBytes(args["rgb"], transfer.transmit, expected) || transfer.transmit.size() != expected)
      return reject("INVALID_ARGUMENT", "Expected 3 RGB bytes per pixel or a single RGB color for fill");
    if (fill) {
      const std::string color = transfer.transmit;
      transfer.transmit.reserve(length);
      while (transfer.transmit.size() < length) transfer.transmit += color;
    }
    std::string ignored;
    if (hardware_.transferPeripheral(kind, state.spec, transfer, ignored) != TransferResult::Ok)
      return reject("HARDWARE_ERROR", "WS2812 frame could not be sent");
    data["written"] = state.spec.pixel_count; data["physical_verified"] = false;
    return true;
  }
  PeripheralTransfer transfer;
  if (!parseTransfer(kind, action, args, transfer)) return reject("INVALID_ARGUMENT", "Invalid transfer arguments");
  std::string received;
  const auto result = hardware_.transferPeripheral(kind, state.spec, transfer, received);
  if (result == TransferResult::Busy) return reject("DEVICE_BUSY", "Peripheral cannot accept the entire transfer now");
  if (result != TransferResult::Ok || received.size() > static_cast<size_t>(transfer.receive) ||
      (kind != PeripheralKind::Uart && received.size() != static_cast<size_t>(transfer.receive)))
    return reject("HARDWARE_ERROR", "Peripheral transfer failed or returned an incomplete reply");
  if (kind == PeripheralKind::Uart && action == "write") {
    data["written"] = transfer.transmit.size(); return true;
  }
  auto rx = data["rx"].to<JsonArray>();
  for (unsigned char byte : received) rx.add(byte);
  return true;
}
}  // namespace ai_maker
