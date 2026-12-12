// Production USB/core contracts backed by an in-memory SD filesystem.
#include "device_core.h"
#include "fake_hardware.h"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>

namespace {
void check(bool value, const std::string& why) { if (!value) throw std::runtime_error(why); }
std::string json(JsonVariantConst value) { std::string out; serializeJson(value, out); return out; }
ai_maker::SdFileResult failure(const char* error) { ai_maker::SdFileResult r; r.error = error; return r; }
class FilesHardware : public FakeHardware {
 public:
  bool mounted = false, cleanup_ok = true, files_available = true;
  unsigned io = 0;
  uint32_t clock = 0, operation_ms = 0, expected = 0, expected_crc = 0;
  std::string active;
  std::map<std::string, std::string> files;
  std::set<std::string> directories;
  bool sdAvailable() const override { return true; }
  bool sdFilesAvailable() const override { return files_available; }
  bool sdFilesystemMounted() const override { return mounted; }
  uint32_t monotonicMs() const override { return clock; }
  ai_maker::SdSnapshot mountSd(const ai_maker::SdSpec&) override {
    ++io; clock += operation_ms; mounted = true; ai_maker::SdSnapshot r;
    r.tested = r.initialized = r.read_ok = r.filesystem_mounted = true;
    r.present = 1; r.card_type = "sd"; r.capacity_bytes = uint64_t{32} * 1024 * 1024 * 1024; r.sector_size = 512;
    return r;
  }
  bool releaseSd() override {
    ++io; clock += operation_ms; if (!cleanup_ok) return false;
    mounted = false; active.clear(); directories.clear(); return true;
  }
  ai_maker::SdFileResult sdCreateDirectory(const std::string& name) override {
    ++io; const auto path = "/ai_maker_test/" + name;
    if (!directories.insert(path).second) return failure("FILE_EXISTS");
    ai_maker::SdFileResult r; r.ok = true; r.path = path; return r;
  }
  ai_maker::SdFileResult sdUploadBegin(const std::string& path, uint32_t size, uint32_t crc) override {
    ++io; if (!active.empty()) return failure("SD_UPLOAD_ACTIVE");
    if (!directories.count(path.substr(0, path.rfind('/')))) return failure("INVALID_ARGUMENT");
    if (files.count(path)) return failure("FILE_EXISTS");
    active = path; files[path] = ""; expected = size; expected_crc = crc;
    ai_maker::SdFileResult r; r.ok = true; r.path = path; r.size = size; return r;
  }
  ai_maker::SdFileResult sdUploadChunk(uint32_t offset, const std::string& data) override {
    ++io; clock += operation_ms;
    if (active.empty()) return failure("SD_UPLOAD_REQUIRED");
    auto& target = files.at(active);
    if (offset != target.size()) return failure("SD_OFFSET_MISMATCH");
    if (target.size() + data.size() > expected) return failure("SD_SIZE_MISMATCH");
    target += data;
    ai_maker::SdFileResult r; r.ok = true; r.path = active; r.size = expected; r.next_offset = static_cast<uint32_t>(target.size()); return r;
  }
  ai_maker::SdFileResult sdUploadCommit() override {
    ++io; if (active.empty()) return failure("SD_UPLOAD_REQUIRED");
    if (files.at(active).size() != expected) return failure("SD_SIZE_MISMATCH");
    if (ai_maker::pageCrc32(files.at(active)) != expected_crc) return failure("SD_CRC_MISMATCH");
    ai_maker::SdFileResult r; r.ok = true; r.path = active; r.size = expected; r.crc32 = expected_crc; active.clear(); return r;
  }
  ai_maker::SdFileResult sdUploadAbort() override {
    ++io; ai_maker::SdFileResult r; r.ok = true; r.path = active;
    if (!active.empty()) r.size = r.next_offset = static_cast<uint32_t>(files.at(active).size());
    active.clear(); return r;
  }
  ai_maker::SdFileResult sdReadFile(const std::string& path, uint32_t offset, uint32_t bytes) override {
    ++io; if (!files.count(path)) return failure("FILE_NOT_FOUND");
    const auto& data = files.at(path); if (offset > data.size()) return failure("INVALID_ARGUMENT");
    ai_maker::SdFileResult r; r.ok = true; r.path = path; r.size = static_cast<uint32_t>(data.size()); r.offset = offset;
    r.data = data.substr(offset, bytes); r.eof = offset + r.data.size() == data.size(); return r;
  }
  ai_maker::SdFileResult sdListFiles(const std::string& path, uint32_t offset, uint32_t limit) override {
    ++io; ai_maker::SdFileResult r; r.ok = true; r.path = path;
    std::vector<ai_maker::SdFileEntry> all;
    for (const auto& item : files) if (item.first.substr(0, item.first.rfind('/')) == path)
      all.push_back({item.first.substr(item.first.rfind('/') + 1), static_cast<uint32_t>(item.second.size()), false});
    if (offset > all.size()) return failure("INVALID_ARGUMENT");
    const auto end = std::min(all.size(), static_cast<size_t>(offset + limit));
    r.entries.assign(all.begin() + offset, all.begin() + end); r.eof = end == all.size(); r.next_offset = static_cast<uint32_t>(end); return r;
  }
};
const std::string spec = R"({"clk":1,"cmd":8,"d0":13,"d1":2,"d2":9,"d3":12,"cd":5,"frequency_khz":20000})";
const std::string run = "0123456789abcdef0123456789abcdef", directory = "/ai_maker_test/" + run, file = directory + "/test.bin";
struct Link {
  FilesHardware hw; ai_maker::DeviceCore core{hw}; std::string session = "sd-files"; uint32_t now = 100;
  Link() { core.begin(); }
  JsonDocument call(const std::string& op, const std::string& args = "{}") {
    JsonDocument request, reply; request["kind"] = "request"; request["protocol_version"] = 1;
    request["request_id"] = "files"; request["session_id"] = session; request["op"] = op;
    std::string wire = json(request.as<JsonVariantConst>()); wire.pop_back(); wire += ",\"args\":" + args + "}";
    check(!deserializeJson(reply, core.process(wire, now)), "valid JSON reply"); return reply;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto r = call(op, args); check(r["ok"] == true, op + ": " + r["code"].as<std::string>()); return r;
  }
  void error(const std::string& op, const std::string& args, const char* code) {
    auto r = call(op, args); check(r["ok"] == false && r["code"] == code, op + " expected " + code + ", got " + r["code"].as<std::string>());
  }
  void mount() { ok("session.open"); ok("sd.mount", spec); }
  void create() { ok("sd.directory.create", "{\"name\":\"" + run + "\"}"); }
  void begin(const std::string& data, uint32_t crc = 0, bool wrong = false) {
    ok("sd.file.begin", "{\"path\":\"" + file + "\",\"bytes\":" + std::to_string(data.size()) + ",\"crc32\":" + std::to_string(wrong ? crc : ai_maker::pageCrc32(data)) + "}");
  }
};
void contracts() {
  Link l; check(l.ok("device.info")["data"]["capabilities"]["sd_files"] == true, "capability");
  l.error("sd.mount", spec, "SESSION_REQUIRED"); l.mount();
  auto s = l.ok("sd.status"); check(s["data"]["filesystem_mounted"] == true && s["data"]["pins_claimed"] == true, "mounted ownership");
  l.error("gpio.setup", R"({"pin":1,"mode":"output"})", "RESOURCE_CONFLICT");
  l.error("sd.probe", spec, "RESOURCE_CONFLICT");
  l.session = "other"; l.error("sd.file.abort", "{}", "SESSION_REQUIRED");
  l.session = "sd-files"; l.ok("sd.release"); l.error("sd.file.abort", "{}", "SD_NOT_MOUNTED");
  check(l.ok("sd.status")["data"]["filesystem_mounted"] == false, "unmounted status");
  Link old; old.hw.files_available = false; old.ok("session.open"); old.error("sd.mount", spec, "UNSUPPORTED_CAPABILITY");
}
void validation() {
  Link l; l.mount(); const auto io = l.hw.io;
  for (const auto* args : {R"({"name":"../outside"})",R"({"name":"0123456789ABCDEF"})",R"({"name":true})"})
    l.error("sd.directory.create", args, "INVALID_ARGUMENT");
  for (const auto* name : {"../private", "../../outside", "/nvs/key", "/ai_maker_test/0123456789abcdef/a/../b", "/ai_maker_test/0123456789abcdef/..x", "/ai_maker_test/0123456789abcdef/a\\b"})
    l.error("sd.file.read", "{\"path\":\"" + std::string(name) + "\",\"offset\":0,\"bytes\":10}", "INVALID_ARGUMENT");
  l.error("sd.file.write", R"({"offset":true,"data":"YQ=="})", "INVALID_ARGUMENT");
  l.error("sd.file.write", R"({"offset":0,"data":"!!!"})", "INVALID_ARGUMENT");
  l.error("sd.files.list", "{\"path\":\"" + directory + "\",\"offset\":0,\"limit\":9}", "INVALID_ARGUMENT");
  l.error("sd.file.begin", "{\"path\":\"" + file + "\",\"bytes\":1048577,\"crc32\":0}", "INVALID_ARGUMENT");
  check(l.hw.io == io, "invalid parameters cannot access filesystem");
}
void roundtrip() {
  Link l; l.mount(); l.create(); std::string data(1703, '\0');
  for (size_t n = 0; n < data.size(); ++n) data[n] = static_cast<char>((n * 29 + n / 7) & 255);
  l.begin(data);
  for (size_t off = 0; off < data.size(); off += ai_maker::kSdFileChunkBytes) {
    const auto chunk = data.substr(off, ai_maker::kSdFileChunkBytes);
    auto r = l.ok("sd.file.write", "{\"offset\":" + std::to_string(off) + ",\"data\":\"" + ai_maker::encodePageBase64(chunk) + "\"}");
    check(r["data"]["bytes"] == chunk.size() && r["data"]["next_offset"] == off + chunk.size(), "chunk contract");
  }
  auto committed = l.ok("sd.file.commit"); check(committed["data"]["crc32"] == ai_maker::pageCrc32(data), "commit CRC");
  std::string restored;
  for (size_t off = 0; off < data.size(); off += 768) {
    auto r = l.ok("sd.file.read", "{\"path\":\"" + file + "\",\"offset\":" + std::to_string(off) + ",\"bytes\":768}");
    std::string bytes; check(ai_maker::decodePageBase64(r["data"]["data"].as<std::string>(), bytes, 768), "base64 reply"); restored += bytes;
  }
  check(restored == data, "binary data including NUL roundtrips");
  l.error("sd.file.begin", "{\"path\":\"" + file + "\",\"bytes\":1,\"crc32\":0}", "FILE_EXISTS");
  check(l.hw.files.at(file) == data, "existing card files cannot be overwritten");
  auto list = l.ok("sd.files.list", "{\"path\":\"" + directory + "\",\"offset\":0,\"limit\":8}");
  check(list["data"]["entries"].size() == 1 && list["data"]["next_offset"].isNull(), "listing contract");
  check(l.hw.saves == 0, "file API does not persist teaching configuration");
}
void failure_and_cleanup() {
  Link l; l.mount(); l.create(); l.begin("a", 123, true);
  l.error("sd.file.write", R"({"offset":1,"data":"YQ=="})", "SD_OFFSET_MISMATCH");
  l.error("sd.file.commit", "{}", "SD_SIZE_MISMATCH");
  l.ok("sd.file.write", R"({"offset":0,"data":"YQ=="})"); l.error("sd.file.commit", "{}", "SD_CRC_MISMATCH");
  l.ok("sd.file.abort"); check(l.hw.files.at(file) == "a", "abort keeps only newly created partial, no deletion");
  l.hw.cleanup_ok = false; l.error("sd.release", "{}", "HARDWARE_ERROR");
  check(l.ok("sd.status")["data"]["pins_claimed"] == true, "cleanup failure retains ownership");
  l.now += ai_maker::kLeaseMs; l.core.tick(l.now); l.error("session.open", "{}", "HARDWARE_ERROR");
  l.hw.cleanup_ok = true; l.ok("session.open"); check(!l.hw.mounted, "new owner must finish cleanup first");
}
void slow_files_and_empty() {
  Link l; l.hw.clock = 0xffffff00U; l.hw.operation_ms = 9000; l.mount();
  l.now += 9000; l.core.tick(l.now); l.ok("session.heartbeat"); l.create(); l.begin("");
  auto r = l.ok("sd.file.commit"); check(r["data"]["bytes"] == 0 && r["data"]["crc32"] == 0, "empty file CRC contract");
  l.ok("sd.release"); l.now += 9000; l.core.tick(l.now); l.ok("session.heartbeat");
}
}  // namespace
int main(int argc, char** argv) {
  if (argc == 2 && std::string(argv[1]) == "--stdio") {
    Link l; std::string line; const auto start = std::chrono::steady_clock::now();
    while (std::getline(std::cin, line)) {
      const auto now = static_cast<uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count());
      l.core.tick(now); std::cout << l.core.process(line, now) << std::endl;
    }
    return 0;
  }
  try { contracts(); validation(); roundtrip(); failure_and_cleanup(); slow_files_and_empty(); std::cout << "PASS SD files: capabilities, ownership, validation, roundtrip, no overwrite, failures, cleanup and lease\n"; }
  catch (const std::exception& e) { std::cerr << "FAIL SD files: " << e.what() << '\n'; return 1; }
  return 0;
}
