#include "device_core.h"
#include <array>

namespace ai_maker {
namespace {
void fail(JsonDocument& reply, const char* code, const char* message) {
  reply["ok"] = false; reply["code"] = code; reply["message"] = message; reply.remove("data");
}
std::array<int, 7> pins(const SdSpec& s) { return {{s.clk, s.cmd, s.d0, s.d1, s.d2, s.d3, s.cd}}; }
bool empty(JsonObjectConst args) { return args.size() == 0; }
}  // namespace

bool DeviceCore::sdPin(int pin) const {
  if (!sd_claimed_ || pin < 0) return false;
  for (int p : pins(sd_spec_)) if (p == pin) return true;
  return false;
}

bool DeviceCore::releaseSdDevice() {
  if (!sd_claimed_) return true;
  const bool ok = hardware_.releaseSd();
  sd_report_.filesystem_mounted = hardware_.sdFilesystemMounted();
  sd_report_.cleanup_ok = ok;
  if (ok) {
    sd_claimed_ = false;
    if (sd_report_.error == "SD_CLEANUP_FAILED") sd_report_.error.clear();
  } else sd_report_.error = "SD_CLEANUP_FAILED";
  return ok;
}

void DeviceCore::writeSdInfo(JsonObject target) const {
  target["tested"] = sd_report_.tested;
  if (sd_report_.present < 0) target["present"] = nullptr;
  else target["present"] = sd_report_.present != 0;
  target["initialized"] = sd_report_.initialized; target["read_ok"] = sd_report_.read_ok;
  target["cleanup_ok"] = sd_report_.cleanup_ok; target["pins_claimed"] = sd_claimed_;
  target["card_type"] = sd_report_.card_type; target["capacity_bytes"] = sd_report_.capacity_bytes;
  target["sector_size"] = sd_report_.sector_size; target["sector0_crc32"] = sd_report_.sector0_crc32;
  target["error"] = sd_report_.error;
  auto p = target["pins"].to<JsonObject>();
  p["clk"] = sd_spec_.clk; p["cmd"] = sd_spec_.cmd; p["d0"] = sd_spec_.d0;
  p["d1"] = sd_spec_.d1; p["d2"] = sd_spec_.d2; p["d3"] = sd_spec_.d3; p["cd"] = sd_spec_.cd;
  target["frequency_khz"] = sd_spec_.frequency_khz; target["bus_width"] = sd_spec_.bus_width;
  target["filesystem_mounted"] = sd_report_.filesystem_mounted; target["physical_verified"] = false;
}

void DeviceCore::dispatchSd(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!hardware_.sdAvailable()) return fail(response, "UNSUPPORTED_CAPABILITY", "SDMMC probe is unavailable");
  if (op == "sd.status" || op == "sd.release") {
    if (!empty(args)) return fail(response, "INVALID_ARGUMENT", "SD status/release takes no arguments");
    if (op == "sd.release") {
      const uint32_t started = hardware_.monotonicMs();
      const bool released = releaseSdDevice();
      last_seen_ms_ += static_cast<uint32_t>(hardware_.monotonicMs() - started);
      if (!released) return fail(response, "HARDWARE_ERROR", "SD cleanup failed; GPIO ownership retained, retry sd.release");
    }
    writeSdInfo(response["data"].as<JsonObject>()); return;
  }
  const bool onboard = op == "sd.onboard.probe";
  if (onboard && !onboardCamera())
    return fail(response, "UNSUPPORTED_CAPABILITY", "Use the N16R8 CAM board profile");
  if (op != "sd.probe" && op != "sd.mount" && !onboard) return dispatchSdFiles(op, args, response);
  if (op == "sd.mount" && !hardware_.sdFilesAvailable())
    return fail(response, "UNSUPPORTED_CAPABILITY", "SD filesystem operations are unavailable");
  if (storage_fault_) return fail(response, "STORAGE_ERROR", "Repair teaching configuration before hardware tests");
  SdSpec next = camSdSpec();
  if (onboard) {
    if (!empty(args)) return fail(response, "INVALID_ARGUMENT", "Onboard SD probe takes no arguments");
  } else {
    const char* names[] = {"clk", "cmd", "d0", "d1", "d2", "d3", "cd", "frequency_khz"};
    if (args.size() != 8) return fail(response, "INVALID_ARGUMENT", "SD probe requires seven GPIOs and frequency_khz");
    for (const auto* name : names) if (!args[name].is<int>() || args[name].is<bool>())
      return fail(response, "INVALID_ARGUMENT", "SD pins and frequency_khz must be integers");
    next = {args["clk"].as<int>(), args["cmd"].as<int>(), args["d0"].as<int>(), args["d1"].as<int>(),
            args["d2"].as<int>(), args["d3"].as<int>(), args["cd"].as<int>(), args["frequency_khz"].as<int>(), 4};
  }
  if (next.frequency_khz < 400 || next.frequency_khz > 20000)
    return fail(response, "INVALID_ARGUMENT", "SD frequency must be 400..20000 kHz");
  const auto signals = pins(next);
  for (size_t i = 0; i < signals.size(); ++i) {
    const int pin = signals[i];
    if (pin == -1 && (i == 6 || onboard)) continue;
    if (!validPin(pin) || activeCameraPin(pin) || (pinReserved(pin) && !(onboard && activeOnboardSdPin(pin))))
      return fail(response, "INVALID_ARGUMENT", "SD GPIO is invalid or reserved");
    for (size_t j = 0; j < i; ++j) if (pin == signals[j])
      return fail(response, "INVALID_ARGUMENT", "SD signals must use distinct GPIOs");
  }
  if (sd_claimed_) return fail(response, "RESOURCE_CONFLICT", "Release failed SD resources with sd.release before probing");
  for (int pin : signals) {
    if (pin < 0 || (onboard && activeOnboardSdPin(pin))) continue;
    const auto owner = pinOwner(pin);
    if (!owner.empty()) {
      const auto message = "SD GPIO " + std::to_string(pin) + " is claimed by " + owner;
      return fail(response, "RESOURCE_CONFLICT", message.c_str());
    }
  }
  // Synchronous single-owner probe. No persistent mapping or filesystem mount.
  sd_spec_ = next; sd_claimed_ = true;
  const uint32_t started = hardware_.monotonicMs();
  sd_report_ = op == "sd.mount" ? hardware_.mountSd(next) : hardware_.probeSd(next);
  // The serialized SDK heartbeat cannot run during this blocking command.
  // Preserve the full lease after hardware work, including millis() wrap.
  last_seen_ms_ += static_cast<uint32_t>(hardware_.monotonicMs() - started);
  sd_claimed_ = sd_report_.filesystem_mounted || !sd_report_.cleanup_ok;
  writeSdInfo(response["data"].as<JsonObject>());
}
}  // namespace ai_maker
