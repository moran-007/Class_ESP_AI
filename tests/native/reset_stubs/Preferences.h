#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

enum PreferenceType { PT_STR, PT_BLOB, PT_INVALID };

class Preferences {
 public:
  struct Value { PreferenceType type; std::vector<uint8_t> bytes; };
  enum class Fault { Fail, FailAfter, NoEffect, Corrupt, PowerAfter };
  struct PowerLoss {};
  inline static std::map<std::string, std::map<std::string, Value>> stores;
  inline static std::map<std::string, Fault> faults;
  inline static std::vector<std::string> operations;
  inline static int power_after = -1;
  static void reset() { stores.clear(); faults.clear(); operations.clear(); power_after = -1; }
  static void fault(const std::string& operation, Fault kind) { faults[operation] = kind; }
  static void seedString(const std::string& space, const std::string& key, const std::string& value) {
    stores[space][key] = {PT_STR, std::vector<uint8_t>(value.begin(), value.end())};
    stores[space][key].bytes.push_back(0);
  }
  static void seedBlob(const std::string& space, const std::string& key, const std::vector<uint8_t>& value) {
    stores[space][key] = {PT_BLOB, value};
  }
  static bool exists(const std::string& space, const std::string& key) {
    return stores[space].count(key) != 0;
  }
  static std::string stringAt(const std::string& space, const std::string& key) {
    const auto& bytes = stores.at(space).at(key).bytes;
    return bytes.empty() ? "" : std::string(reinterpret_cast<const char*>(bytes.data()), bytes.size() - 1);
  }
  bool begin(const char* name, bool read_only = false, const char* = nullptr) {
    if (started_ || !name || take("begin:" + std::string(name), Fault::Fail)) return false;
    space_ = name; read_only_ = read_only; started_ = true; return true;
  }
  void end() { started_ = false; }
  bool isKey(const char* key) { return getType(key) != PT_INVALID; }
  PreferenceType getType(const char* key) {
    if (!started_ || !key || !exists(space_, key)) return PT_INVALID;
    return stores[space_][key].type;
  }
  size_t getStringLength(const char* key) {
    if (getType(key) != PT_STR || take(op("getStringLength", key), Fault::Fail)) return 0;
    return stores[space_][key].bytes.size();
  }
  size_t getString(const char* key, char* output, size_t limit) {
    const size_t length = getStringLength(key);
    if (!length || length > limit || !output || take(op("getString", key), Fault::Fail)) return 0;
    std::memcpy(output, stores[space_][key].bytes.data(), length); return length;
  }
  size_t getBytesLength(const char* key) {
    if (getType(key) != PT_BLOB || take(op("getBytesLength", key), Fault::Fail)) return 0;
    return stores[space_][key].bytes.size();
  }
  size_t getBytes(const char* key, void* output, size_t limit) {
    const size_t length = getBytesLength(key);
    if (!length || length > limit || !output || take(op("getBytes", key), Fault::Fail)) return 0;
    std::memcpy(output, stores[space_][key].bytes.data(), length); return length;
  }
  size_t putString(const char* key, const char* value) {
    if (!writable(key) || !value) return 0;
    const auto operation = op("putString", key);
    if (take(operation, Fault::Fail)) return 0;
    const size_t length = std::strlen(value);
    if (!take(operation, Fault::NoEffect)) {
      seedString(space_, key, value);
      if (take(operation, Fault::Corrupt)) stores[space_][key].bytes[0] ^= 1;
    }
    committed(operation); return length;
  }
  size_t putBytes(const char* key, const void* value, size_t length) {
    if (!writable(key) || !value || !length) return 0;
    const auto operation = op("putBytes", key);
    if (take(operation, Fault::Fail)) return 0;
    if (!take(operation, Fault::NoEffect)) {
      const auto* bytes = static_cast<const uint8_t*>(value);
      seedBlob(space_, key, std::vector<uint8_t>(bytes, bytes + length));
      if (take(operation, Fault::Corrupt)) stores[space_][key].bytes.back() ^= 1;
    }
    committed(operation); return length;
  }
  bool clear() {
    if (!started_ || read_only_) return false;
    const auto operation = "clear:" + space_;
    if (take(operation, Fault::Fail)) return false;
    if (!take(operation, Fault::NoEffect)) stores[space_].clear();
    committed(operation); return true;
  }
  bool remove(const char* key) {
    if (!writable(key) || !exists(space_, key)) return false;
    const auto operation = op("remove", key);
    if (take(operation, Fault::Fail)) return false;
    if (!take(operation, Fault::NoEffect)) stores[space_].erase(key);
    const bool fail_after = take(operation, Fault::FailAfter);
    committed(operation); return !fail_after;
  }

 private:
  bool started_ = false, read_only_ = false;
  std::string space_;
  std::string op(const char* operation, const char* key) const { return std::string(operation) + ":" + space_ + ":" + key; }
  bool writable(const char* key) const { return started_ && !read_only_ && key; }
  static bool take(const std::string& operation, Fault kind) {
    const auto found = faults.find(operation);
    if (found == faults.end() || found->second != kind) return false;
    faults.erase(found); return true;
  }
  static void committed(const std::string& operation) {
    operations.push_back(operation);
    if (take(operation, Fault::PowerAfter) || (power_after > 0 && --power_after == 0)) throw PowerLoss{};
  }
};
