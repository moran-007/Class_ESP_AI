#include "device_core.h"
#include <cstring>

namespace ai_maker {
namespace {
bool hostname(const std::string& value) {
  if (value.empty() || value.size() > 128) return false;
  size_t label = 0;
  for (size_t i = 0; i < value.size(); ++i) {
    const unsigned char c = value[i];
    if (c == '.') {
      if (!label || value[i - 1] == '-') return false;
      label = 0;
    } else {
      if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || (c == '-' && label))) return false;
      if (++label > 63) return false;
    }
  }
  return label && value.back() != '-';
}

bool oneSettingsObject(const std::string& source) {
  const auto blank = [](char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; };
  size_t begin = 0;
  while (begin < source.size() && blank(source[begin])) ++begin;
  if (begin == source.size() || source[begin] != '{') return false;
  int depth = 0; bool quoted = false, escaped = false;
  for (size_t i = begin; i < source.size(); ++i) {
    const char c = source[i];
    if (quoted) {
      if (escaped) escaped = false;
      else if (c == '\\') escaped = true;
      else if (c == '"') quoted = false;
    } else if (c == '"') quoted = true;
    else if (c == '{' || c == '[') ++depth;
    else if (c == '}' || c == ']') {
      if (--depth < 0) return false;
      if (!depth) {
        for (++i; i < source.size(); ++i) if (!blank(source[i])) return false;
        return true;
      }
    }
  }
  return false;
}

bool localTime(const std::string& value) {
  if (value.size() != 19) return false;
  for (size_t i = 0; i < value.size(); ++i) {
    if (i == 4 || i == 7) { if (value[i] != '-') return false; }
    else if (i == 10) { if (value[i] != 'T') return false; }
    else if (i == 13 || i == 16) { if (value[i] != ':') return false; }
    else if (value[i] < '0' || value[i] > '9') return false;
  }
  const auto pair = [&](size_t at) { return (value[at] - '0') * 10 + value[at + 1] - '0'; };
  return pair(5) >= 1 && pair(5) <= 12 && pair(8) >= 1 && pair(8) <= 31 &&
      pair(11) <= 23 && pair(14) <= 59 && pair(17) <= 59;
}

bool parseSettings(JsonObjectConst args, ClockSpec& spec, bool stored = false) {
  if (args.size() != (stored ? 4U : 3U) || !args["enabled"].is<bool>() ||
      !args["timezone_minutes"].is<int>() || args["timezone_minutes"].is<bool>() ||
      !args["server"].is<const char*>()) return false;
  if (stored && (!args["schema_version"].is<int>() || args["schema_version"].is<bool>() ||
                 args["schema_version"] != 1)) return false;
  const auto server = args["server"].as<JsonString>();
  if (std::strlen(server.c_str()) != server.size()) return false;
  const int offset = args["timezone_minutes"];
  const std::string name(server.c_str(), server.size());
  if (offset < -720 || offset > 840 || !hostname(name)) return false;
  spec.enabled = args["enabled"]; spec.timezone_minutes = offset; spec.server = name;
  return true;
}

std::string record(const ClockSpec& spec) {
  JsonDocument document;
  document["schema_version"] = 1; document["enabled"] = spec.enabled;
  document["timezone_minutes"] = spec.timezone_minutes; document["server"] = spec.server;
  std::string value; serializeJson(document, value); return value;
}

void reject(JsonDocument& response, const char* code, const char* message) {
  response["ok"] = false; response["code"] = code; response["message"] = message;
  response.remove("data");
}
}

bool DeviceCore::applyEffectiveClock(const ClockSpec& spec) {
  ClockSpec effective = spec;
  // TLS uses network time even when the clock display feature is disabled.
  effective.enabled = effective.enabled || voice_config_.enabled;
  return hardware_.applyClock(effective);
}

void DeviceCore::loadClock() {
  if (!hardware_.clockAvailable()) return;
  clock_spec_ = ClockSpec{}; clock_saved_ = false; clock_error_.clear(); clock_record_.clear();
  if (!hardware_.loadClock(clock_record_)) { clock_error_ = "storage_error"; return; }
  if (!clock_record_.empty()) {
    JsonDocument stored;
    if (clock_record_.size() > 256 || clock_record_.find('\0') != std::string::npos || !oneSettingsObject(clock_record_) ||
        deserializeJson(stored, clock_record_) || !parseSettings(stored.as<JsonObjectConst>(), clock_spec_, true)) {
      clock_spec_ = ClockSpec{}; clock_error_ = "config_invalid"; return;
    }
    clock_saved_ = true;
  }
  if (!applyEffectiveClock(clock_spec_)) clock_error_ = "hardware_error";
}

void DeviceCore::tickClock(uint32_t) {
  if (hardware_.clockAvailable()) hardware_.serviceClock(!wifi_ip_.empty());
}

void DeviceCore::writeClockInfo(JsonObject target) const {
  const auto time = hardware_.clockStatus();
  const bool valid = clock_spec_.enabled && clock_error_ != "rollback_failed" &&
      time.valid && time.source == "ntp" && time.epoch >= 1700000000 && localTime(time.local);
  target["enabled"] = clock_spec_.enabled; target["timezone_minutes"] = clock_spec_.timezone_minutes;
  target["server"] = clock_spec_.server; target["saved"] = clock_saved_;
  target["valid"] = valid; target["source"] = valid ? "ntp" : "none";
  target["epoch"] = valid ? time.epoch : int64_t{0}; target["local"] = valid ? time.local : "";
  target["uptime_ms"] = time.uptime_ms; target["connected"] = time.connected;
  target["sync_pending"] = time.sync_pending; target["error"] = clock_error_;
}

void DeviceCore::dispatchClock(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!hardware_.clockAvailable()) return reject(response, "UNSUPPORTED_CAPABILITY", "Network clock unavailable");
  if (op == "clock.configure") {
    ClockSpec candidate;
    if (!parseSettings(args, candidate))
      return reject(response, "INVALID_ARGUMENT", "Expected boolean enabled, integer timezone_minutes (-720..840), and ASCII server hostname (1..128)");
    const std::string next = record(candidate);
    if (!hardware_.saveClock(next)) {
      // A failed NVS commit can leave the save outcome unknown. Restore the
      // previous record explicitly, while leaving the live clock untouched.
      const bool restored = hardware_.saveClock(clock_record_);
      clock_error_ = restored ? "storage_error" : "rollback_failed";
      if (!restored) clock_saved_ = false;
      return reject(response, "STORAGE_ERROR", restored ?
        "Clock settings save failed; previous record and runtime settings retained" :
        "Clock settings save and rollback were not confirmed; inspect status and configure explicitly");
    }
    if (!applyEffectiveClock(candidate)) {
      const bool restored_storage = hardware_.saveClock(clock_record_);
      const bool restored_runtime = applyEffectiveClock(clock_spec_);
      clock_error_ = restored_storage && restored_runtime ? "hardware_error" : "rollback_failed";
      if (!restored_storage) clock_saved_ = false;
      return reject(response, "HARDWARE_ERROR", restored_storage && restored_runtime ?
        "Clock configuration failed; previous settings restored" :
        "Clock configuration failed and rollback was not confirmed; inspect status and configure explicitly");
    }
    clock_spec_ = candidate; clock_record_ = next; clock_saved_ = true; clock_error_.clear();
  } else {
    if (args.size()) return reject(response, "INVALID_ARGUMENT", "Clock status and sync take no arguments");
    if (op == "clock.sync") {
      if (!clock_spec_.enabled) return reject(response, "CLOCK_DISABLED", "Enable the network clock before synchronizing");
      if (!hardware_.requestClockSync()) return reject(response, "HARDWARE_ERROR", "Clock sync request was not accepted");
    } else if (op != "clock.status") return reject(response, "UNSUPPORTED_OPERATION", "Unknown clock operation");
  }
  writeClockInfo(response["data"].as<JsonObject>());
}

}  // namespace ai_maker
