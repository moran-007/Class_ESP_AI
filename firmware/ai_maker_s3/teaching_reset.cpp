#include "teaching_reset.h"
#include <Preferences.h>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <initializer_list>

namespace ai_maker {
namespace {
constexpr const char* kSystemNamespace = "ai-maker-sys";
constexpr const char* kPendingKey = "pending";
constexpr size_t kMaxWifiBytes = 256;
constexpr size_t kHeaderBytes = 8;
constexpr size_t kCrcBytes = 4;
constexpr size_t kMaxTaskBytes = kHeaderBytes + kMaxWifiBytes + kCrcBytes;

struct ResetTask {
  bool keep_wifi = false, has_wifi = false;
  size_t wifi_bytes = 0;
  std::array<char, kMaxWifiBytes + 1> wifi{};
};

uint32_t crc32(const uint8_t* bytes, size_t length) {
  uint32_t result = 0xffffffffU;
  for (size_t index = 0; index < length; ++index) {
    result ^= bytes[index];
    for (unsigned bit = 0; bit < 8; ++bit)
      result = (result >> 1) ^ ((result & 1U) ? 0xedb88320U : 0U);
  }
  return ~result;
}

bool readWifi(Preferences& data, ResetTask& task) {
  task.has_wifi = data.isKey("wifi");
  if (!task.has_wifi) return true;
  // Preferences reports string length including its trailing NUL. Read into a
  // fixed buffer; a malformed/wrong-type credential is never silently dropped.
  const size_t length = data.getStringLength("wifi");
  if (!length || length > task.wifi.size() ||
      data.getString("wifi", task.wifi.data(), task.wifi.size()) != length ||
      task.wifi[length - 1] != '\0' || std::strlen(task.wifi.data()) + 1 != length) return false;
  task.wifi_bytes = length - 1;
  return true;
}

size_t encodeTask(const ResetTask& task, std::array<uint8_t, kMaxTaskBytes>& bytes) {
  bytes.fill(0);
  bytes[0] = 'T'; bytes[1] = 'R'; bytes[2] = 1;
  bytes[3] = (task.keep_wifi ? 1U : 0U) | (task.has_wifi ? 2U : 0U);
  bytes[4] = static_cast<uint8_t>(task.wifi_bytes);
  bytes[5] = static_cast<uint8_t>(task.wifi_bytes >> 8);
  std::memcpy(bytes.data() + kHeaderBytes, task.wifi.data(), task.wifi_bytes);
  const size_t payload = kHeaderBytes + task.wifi_bytes;
  const uint32_t checksum = crc32(bytes.data(), payload);
  for (size_t index = 0; index < kCrcBytes; ++index)
    bytes[payload + index] = static_cast<uint8_t>(checksum >> (index * 8));
  return payload + kCrcBytes;
}

bool readTask(Preferences& system, ResetTask& task) {
  std::array<uint8_t, kMaxTaskBytes> bytes{};
  const size_t length = system.getBytesLength(kPendingKey);
  if (length < kHeaderBytes + kCrcBytes || length > bytes.size() ||
      system.getBytes(kPendingKey, bytes.data(), bytes.size()) != length) return false;
  const size_t wifi_bytes = size_t{bytes[4]} | (size_t{bytes[5]} << 8);
  const bool keep_wifi = (bytes[3] & 1U) != 0, has_wifi = (bytes[3] & 2U) != 0;
  if (bytes[0] != 'T' || bytes[1] != 'R' || bytes[2] != 1 || (bytes[3] & ~3U) || bytes[6] || bytes[7] ||
      wifi_bytes > kMaxWifiBytes || length != kHeaderBytes + wifi_bytes + kCrcBytes ||
      (!keep_wifi && has_wifi) || (!has_wifi && wifi_bytes)) return false;
  const size_t payload = length - kCrcBytes;
  uint32_t checksum = 0;
  for (size_t index = 0; index < kCrcBytes; ++index)
    checksum |= uint32_t{bytes[payload + index]} << (index * 8);
  if (checksum != crc32(bytes.data(), payload) ||
      std::memchr(bytes.data() + kHeaderBytes, 0, wifi_bytes)) return false;
  task.keep_wifi = keep_wifi; task.has_wifi = has_wifi; task.wifi_bytes = wifi_bytes;
  std::memcpy(task.wifi.data(), bytes.data() + kHeaderBytes, wifi_bytes);
  task.wifi[wifi_bytes] = '\0';
  return true;
}

bool sameTask(const ResetTask& left, const ResetTask& right) {
  return left.keep_wifi == right.keep_wifi && left.has_wifi == right.has_wifi &&
      left.wifi_bytes == right.wifi_bytes && std::memcmp(left.wifi.data(), right.wifi.data(), left.wifi_bytes) == 0;
}

bool writeTask(Preferences& system, const ResetTask& task) {
  std::array<uint8_t, kMaxTaskBytes> bytes{};
  const size_t length = encodeTask(task, bytes);
  if (system.putBytes(kPendingKey, bytes.data(), length) != length) return false;
  ResetTask saved;
  return system.isKey(kPendingKey) && readTask(system, saved) && sameTask(saved, task);
}

bool noWorkspaceKeys(Preferences& data) {
  for (const char* key : {"state", "program", "page0", "page1", "voice_assistant"}) if (data.isKey(key)) return false;
  return true;
}

bool finishTask(Preferences& data, Preferences& system, const ResetTask& task) {
  // clear() erases only this already-open namespace, including future user
  // keys. The marker and unrelated system/project namespaces remain intact.
  if (!data.clear() || !noWorkspaceKeys(data) || data.isKey("wifi")) return false;
  if (task.has_wifi && data.putString("wifi", task.wifi.data()) != task.wifi_bytes) return false;
  ResetTask restored;
  if (!noWorkspaceKeys(data) || !readWifi(data, restored) || restored.has_wifi != task.has_wifi ||
      restored.wifi_bytes != task.wifi_bytes || std::memcmp(restored.wifi.data(), task.wifi.data(), task.wifi_bytes) != 0) return false;
  if (!system.remove(kPendingKey)) {
    // A commit error can leave the deletion's outcome unknown. Restore the
    // task if it disappeared; report failure even if that repair succeeds.
    if (!system.isKey(kPendingKey)) writeTask(system, task);
    return false;
  }
  return !system.isKey(kPendingKey);
}

bool resumePending(Preferences& data, Preferences& system) {
  if (!system.isKey(kPendingKey)) return true;
  ResetTask task;
  return readTask(system, task) && finishTask(data, system, task);
}
}  // namespace

bool recoverTeachingReset(Preferences& data) {
  Preferences system;
  if (!system.begin(kSystemNamespace, false)) return false;
  const bool result = resumePending(data, system);
  system.end();
  return result;
}

bool resetTeachingData(Preferences& data, bool keep_wifi) {
  Preferences system;
  if (!system.begin(kSystemNamespace, false)) return false;
  bool result = resumePending(data, system);
  if (result) {
    ResetTask task; task.keep_wifi = keep_wifi;
    result = (!keep_wifi || readWifi(data, task)) && writeTask(system, task) && finishTask(data, system, task);
  }
  system.end();
  return result;
}
}  // namespace ai_maker
