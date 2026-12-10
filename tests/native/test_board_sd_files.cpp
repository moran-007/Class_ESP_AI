// Actual file driver plus an in-memory FAT/POSIX seam. No serial or PC /sdcard IO.
#include "board_sd.h"
#include <driver/gpio.h>
#include <driver/sdmmc_host.h>
#include <sdmmc_cmd.h>
#include <esp_vfs_fat.h>
#include <sd_files_platform.h>
#include <algorithm>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <vector>
namespace {
struct Hardware {
  bool host = false, host_ok = true, slot_ok = true, card_ok = true, read_ok = true, allocation_ok = true;
  bool state_ok = true, deinit_ok = true, detect_ok = true;
  int cd = 0, reset_bad = -1, host_calls = 0, card_calls = 0, reads = 0, deinit_calls = 0;
  unsigned actual_transactions = 0, metadata_attempts = 0;
  std::vector<int> resets;
} hw;
void check(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
void reset() { hw = {}; sd_file_io::reset(); sd_test_fat::api = {}; }
const std::string run = "0123456789abcdef";
const std::string directory = "/ai_maker_test/" + run;
const std::string file = directory + "/note.txt";
uint32_t crc(const std::string& bytes) {
  uint32_t result = 0xffffffffU;
  for (unsigned char c : bytes) { result ^= c; for (int i = 0; i < 8; ++i) result = (result >> 1) ^ ((result & 1U) ? 0xedb88320U : 0U); }
  return result ^ 0xffffffffU;
}
void ok(const ai_maker::SdFileResult& value) { check(value.ok && value.error.empty(), value.error.c_str()); }
void error(const ai_maker::SdFileResult& value, const char* expected) { check(!value.ok && value.error == expected, (value.error + " expected " + expected).c_str()); }
void mount(ai_maker::BoardSd& sd) {
  const auto result = sd.mount({}); check(result.filesystem_mounted && result.read_ok && result.cleanup_ok, "mounted and first sector read");
  check(sd.filesystemMounted(), "mounted getter");
}
void prepare(ai_maker::BoardSd& sd) { mount(sd); ok(sd.createDirectory(run)); }
void write(ai_maker::BoardSd& sd, const std::string& path, const std::string& data) {
  ok(sd.uploadBegin(path, static_cast<uint32_t>(data.size()), crc(data)));
  for (size_t offset = 0; offset < data.size(); offset += ai_maker::kSdFileChunkBytes)
    ok(sd.uploadChunk(static_cast<uint32_t>(offset), data.substr(offset, ai_maker::kSdFileChunkBytes)));
  const auto result = sd.uploadCommit(); ok(result); check(result.size == data.size() && result.crc32 == crc(data), "commit receipt");
}
void mount_is_explicit_nonformatting_and_owns_pins() {
  reset(); ai_maker::BoardSd sd;
  error(sd.readFile(file, 0, 1), "SD_NOT_MOUNTED");
  mount(sd);
  check(!sd_test_fat::api.config.format_if_mount_failed && sd_test_fat::api.config.max_files == 4 &&
      sd_test_fat::api.config.disk_status_check_enable, "FAT mount never formats");
  check(sd_test_fat::api.slot.width == 4 && sd_test_fat::api.host.max_freq_khz == 20000, "reference four-bit mode");
  check(hw.host && hw.resets.empty() && sd_file_io::api.nodes.size() == 1, "mount claims host but creates no folders");
  check(sd.release() && !hw.host && !sd.filesystemMounted(), "unmount releases host");
  for (int p : {1, 8, 13, 2, 9, 12, 5}) check(std::find(hw.resets.begin(), hw.resets.end(), p) != hw.resets.end(), "all owned GPIO reset");
}
void mount_failure_missing_card_and_external_host_never_format() {
  reset(); { ai_maker::BoardSd sd; hw.cd = 1; auto r = sd.mount({}); check(r.error == "NO_CARD" && r.cleanup_ok && sd_test_fat::api.mounts == 0, "absent card no mount"); }
  reset(); { ai_maker::BoardSd sd; hw.host = true; auto r = sd.mount({}); check(r.error == "SD_HOST_FAILED" && hw.deinit_calls == 0 && hw.resets.empty(), "external host untouched"); check(sd_test_fat::api.fat_unregisters == 0 && sd_test_fat::api.vfs_unregisters == 0, "external VFS untouched"); hw.host = false; }
  reset(); { ai_maker::BoardSd sd; sd_test_fat::api.mount_ok = false; auto r = sd.mount({}); check(r.error == "SD_MOUNT_FAILED" && r.cleanup_ok && !r.filesystem_mounted && !sd_test_fat::api.config.format_if_mount_failed, "mount fail no format"); check(sd_test_fat::api.fat_unregisters == 0 && sd_test_fat::api.vfs_unregisters == 0, "failed mount does not unregister unowned VFS"); }
  reset(); { ai_maker::BoardSd sd; hw.allocation_ok = false; auto r = sd.mount({}); check(r.error == "DMA_ALLOCATION_FAILED" && !hw.host && !r.filesystem_mounted, "DMA failure tears down mounted FS"); }
  reset(); { ai_maker::BoardSd sd; hw.read_ok = false; auto r = sd.mount({}); check(r.error == "SD_IO_ERROR" && !hw.host && !r.filesystem_mounted, "sector failure tears down FS"); }
}
void paths_are_bounded_and_writes_require_new_owned_directory() {
  reset(); ai_maker::BoardSd sd; mount(sd);
  for (const auto* name : {"", "../0123456789abcd", "0123456789abcdeF", "0123456789abcdef/extra", "0123456789abcde", "0123456789abcdef0123456789abcdef0"})
    error(sd.createDirectory(name), "INVALID_ARGUMENT");
  error(sd.uploadBegin(file, 0, 0), "INVALID_ARGUMENT");
  ok(sd.createDirectory(run)); error(sd.createDirectory(run), "FILE_EXISTS");
  for (const auto& path : std::vector<std::string>{"/other/a.txt", "/ai_maker_test/../a.txt", directory + "/../a.txt", directory + "/a..txt", directory + "/sub/a.txt", directory + "/" + std::string(65, 'x'), directory + "/.hidden", directory + "/a\\b"})
    error(sd.uploadBegin(path, 0, 0), "INVALID_ARGUMENT");
  error(sd.uploadBegin(file, ai_maker::kMaxSdFileBytes + 1, 0), "SD_SIZE_MISMATCH");
  check(sd_file_io::api.exclusive_creates == 0, "invalid file requests never open/create");
  check(sd.release(), "released"); mount(sd);
  error(sd.uploadBegin(file, 0, 0), "INVALID_ARGUMENT");
}
void file_roundtrip_crc_empty_and_exclusive_create() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  std::string data; for (size_t i = 0; i < 1603; ++i) data.push_back(static_cast<char>((i * 37 + 13) & 255));
  write(sd, file, data);
  error(sd.uploadBegin(file, 0, 0), "FILE_EXISTS");
  std::string read;
  for (uint32_t offset = 0; offset < data.size();) {
    const auto part = sd.readFile(file, offset, 768); ok(part);
    check(part.offset == offset && part.size == data.size() && part.next_offset == offset + part.data.size(), "read offsets");
    offset = part.next_offset; read += part.data;
  }
  check(read == data, "binary readback including nonaligned tail");
  const auto eof = sd.readFile(file, static_cast<uint32_t>(data.size()), 1); ok(eof); check(eof.data.empty() && eof.eof, "EOF empty read");
  write(sd, directory + "/empty.txt", "");
  const auto empty = sd.readFile(directory + "/empty.txt", 0, 3); ok(empty); check(empty.eof && empty.size == 0 && empty.data.empty(), "empty file");
  const auto abort = sd.uploadAbort(); ok(abort); check(abort.path.empty() && abort.size == 0 && abort.crc32 == 0, "idle abort is empty");
}
void upload_order_limits_crc_and_partial_retention() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  ok(sd.uploadBegin(file, 4, crc("test")));
  error(sd.uploadBegin(directory + "/other.txt", 0, 0), "SD_UPLOAD_ACTIVE");
  error(sd.uploadChunk(1, "t"), "SD_OFFSET_MISMATCH");
  error(sd.uploadChunk(0, ""), "SD_SIZE_MISMATCH");
  error(sd.uploadChunk(0, "testx"), "SD_SIZE_MISMATCH");
  ok(sd.uploadChunk(0, "te")); error(sd.uploadCommit(), "SD_SIZE_MISMATCH");
  ok(sd.uploadChunk(2, "sx")); error(sd.uploadCommit(), "SD_CRC_MISMATCH");
  error(sd.uploadChunk(4, "t"), "SD_IO_ERROR");
  const auto aborted = sd.uploadAbort(); ok(aborted); check(aborted.size == 4, "partial count retained");
  check(sd_file_io::api.nodes.at("/sdcard" + file).data == "tesx", "CRC failure/abort does not delete or overwrite file");
  error(sd.uploadCommit(), "SD_UPLOAD_REQUIRED");
}
void short_write_sync_close_and_unmount_failures_are_visible() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  ok(sd.uploadBegin(file, 4, crc("test"))); sd_file_io::api.short_write = true;
  error(sd.uploadChunk(0, "test"), "SD_IO_ERROR"); error(sd.uploadCommit(), "SD_IO_ERROR");
  ok(sd.uploadAbort()); check(sd_file_io::api.nodes.at("/sdcard" + file).data == "tes", "short file retained");
  sd_file_io::api.short_write = false;
  ok(sd.uploadBegin(directory + "/sync.txt", 0, 0)); sd_file_io::api.sync_ok = false;
  error(sd.uploadCommit(), "SD_IO_ERROR"); sd_file_io::api.sync_ok = true;
  ok(sd.uploadBegin(directory + "/close.txt", 0, 0)); sd_file_io::api.close_ok = false;
  error(sd.uploadCommit(), "SD_IO_ERROR"); sd_file_io::api.close_ok = true;
  sd_test_fat::api.unmount_ok = false;
  check(!sd.release() && !hw.host && hw.resets.empty() && !sd.filesystemMounted(), "partial unmount consumes card but retains GPIO");
  sd_test_fat::api.unmount_ok = true; check(sd.release(), "VFS unregister retry");
  check(sd_test_fat::api.unmounts == 1 && sd_test_fat::api.double_unmounts == 0, "consumed card never unmounted twice");
}
void release_upload_close_failure_retains_mount_until_retry() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  ok(sd.uploadBegin(file, 4, crc("test"))); ok(sd.uploadChunk(0, "te"));
  sd_file_io::api.close_ok = false;
  check(!sd.release() && hw.host && sd.filesystemMounted() && hw.resets.empty(), "close failure retains ownership");
  sd_file_io::api.close_ok = true;
  check(sd.release() && !hw.host && !sd.filesystemMounted(), "next cleanup can release resources");
  check(sd_file_io::api.nodes.at("/sdcard" + file).data == "te", "release retains partial file");
}
void read_failures_bounds_and_card_removal_prevent_false_success() {
  reset(); ai_maker::BoardSd sd; prepare(sd); write(sd, file, "test");
  error(sd.readFile(file, 0, 0), "INVALID_ARGUMENT"); error(sd.readFile(file, 0, 769), "INVALID_ARGUMENT");
  error(sd.readFile(file, 5, 1), "INVALID_ARGUMENT"); error(sd.readFile(directory + "/absent.txt", 0, 1), "FILE_NOT_FOUND");
  sd_file_io::api.short_read = true; error(sd.readFile(file, 0, 4), "SD_IO_ERROR"); sd_file_io::api.short_read = false;
  sd_file_io::api.after_io = [] { hw.cd = 1; }; error(sd.readFile(file, 0, 4), "SD_IO_ERROR");
  const auto reads = sd_file_io::api.reads, writes = sd_file_io::api.writes;
  error(sd.readFile(file, 0, 1), "NO_CARD"); error(sd.createDirectory("1111111111111111"), "NO_CARD");
  error(sd.uploadBegin(directory + "/lost.txt", 1, 0), "NO_CARD");
  check(sd_file_io::api.reads == reads && sd_file_io::api.writes == writes, "removed card blocks new I/O");
}
void write_removal_faults_upload_and_directory_conflicts_never_overwrite() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  ok(sd.uploadBegin(file, 4, crc("test"))); sd_file_io::api.after_io = [] { hw.cd = 1; };
  error(sd.uploadChunk(0, "test"), "NO_CARD"); error(sd.uploadCommit(), "NO_CARD");
  sd_file_io::api.after_io = {}; hw.cd = 0; error(sd.uploadCommit(), "NO_CARD"); error(sd.uploadAbort(), "NO_CARD");
  check(sd.release(), "release before root conflict");
  sd_file_io::api.nodes.clear(); sd_file_io::api.nodes["/sdcard"] = {true, ""}; sd_file_io::api.nodes["/sdcard/ai_maker_test"] = {false, "keep"};
  mount(sd); error(sd.createDirectory(run), "SD_IO_ERROR");
  check(sd_file_io::api.nodes.at("/sdcard/ai_maker_test").data == "keep", "existing root file preserved");
}
void directory_pagination_and_scan_bound() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  for (unsigned n = 0; n < 19; ++n) write(sd, directory + "/f" + std::to_string(n) + ".txt", "x");
  std::vector<std::string> names;
  for (uint32_t offset = 0;;) {
    const auto page = sd.listFiles(directory, offset, 8); ok(page);
    check(page.entries.size() <= 8 && page.next_offset == offset + page.entries.size(), "bounded page");
    for (const auto& e : page.entries) { check(!e.directory && e.size == 1, "entry metadata"); names.push_back(e.name); }
    if (page.eof) break;
    offset = page.next_offset;
  }
  check(names.size() == 19, "all pages");
  error(sd.listFiles(directory, 0, 9), "INVALID_ARGUMENT");
  for (unsigned n = 19; n < 257; ++n) sd_file_io::api.nodes["/sdcard" + directory + "/f" + std::to_string(n) + ".txt"] = {false, "x"};
  error(sd.listFiles(directory, 256, 1), "SD_DIRECTORY_LIMIT");
}
esp_err_t actualTransaction(int, sdmmc_command_t*) { ++hw.actual_transactions; return ESP_OK; }
void observed_removal_is_sticky_until_fresh_mount() {
  reset(); ai_maker::BoardSd sd; prepare(sd); write(sd, file, "test");
  sd_test_fat::api.card.host.do_transaction = &actualTransaction;
  hw.cd = 1; error(sd.readFile(file, 0, 4), "NO_CARD");
  auto blocked = sd_test_fat::api.card.host.do_transaction;
  check(blocked && blocked != &actualTransaction, "removal replaces only this card's transaction callback");
  hw.cd = 0;  // A reinserted card must never reuse old FAT state or write grants.
  const auto nodes = sd_file_io::api.nodes.size();
  const auto reads = sd_file_io::api.reads, writes = sd_file_io::api.writes;
  const auto syncs = sd_file_io::api.syncs, closes = sd_file_io::api.closes;
  const auto creates = sd_file_io::api.directory_creates, opens = sd_file_io::api.exclusive_creates;
  error(sd.createDirectory("1111111111111111"), "NO_CARD");
  error(sd.uploadBegin(directory + "/new.txt", 4, crc("test")), "NO_CARD");
  error(sd.uploadChunk(0, "test"), "NO_CARD"); error(sd.uploadCommit(), "NO_CARD");
  error(sd.uploadAbort(), "NO_CARD"); error(sd.readFile(file, 0, 4), "NO_CARD");
  error(sd.listFiles(directory, 0, 8), "NO_CARD");
  check(sd_file_io::api.nodes.size() == nodes && sd_file_io::api.reads == reads && sd_file_io::api.writes == writes &&
      sd_file_io::api.syncs == syncs && sd_file_io::api.closes == closes && sd_file_io::api.directory_creates == creates &&
      sd_file_io::api.exclusive_creates == opens, "latched card refuses every file API without touching filesystem");
  check(sd.release(), "removed card cleanup"); mount(sd);
  check(sd_test_fat::api.card.host.do_transaction != blocked, "fresh card gets a fresh callback");
  error(sd.uploadBegin(directory + "/new.txt", 0, 0), "INVALID_ARGUMENT");
  ok(sd.createDirectory("1111111111111111")); write(sd, "/ai_maker_test/1111111111111111/new.txt", "fresh");
}
void removed_upload_cleanup_cannot_flush_to_replacement_card() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  ok(sd.uploadBegin(file, 4, crc("test"))); ok(sd.uploadChunk(0, "te"));
  sd_test_fat::api.card.host.do_transaction = &actualTransaction;
  sd_file_io::api.metadata_transaction = [] {
    ++hw.metadata_attempts;
    const auto callback = sd_test_fat::api.card.host.do_transaction;
    return !callback || callback(1, nullptr) == ESP_OK;
  };
  hw.cd = 1; error(sd.uploadChunk(2, "st"), "NO_CARD"); hw.cd = 0;
  const auto syncs = sd_file_io::api.syncs;
  error(sd.uploadCommit(), "NO_CARD"); error(sd.uploadAbort(), "NO_CARD");
  check(sd.release(), "release quarantined upload and FAT state");
  check(hw.metadata_attempts == 1 && hw.actual_transactions == 0, "f_close attempts a metadata transaction but replacement card sees none");
  check(sd_file_io::api.syncs == syncs && sd_file_io::api.files.empty(), "removed upload skips explicit sync and consumes descriptor");
  check(sd_test_fat::api.unmounts == 1 && !sd.filesystemMounted(), "old card unmounted once");
}
void partial_unmount_and_host_deinit_have_separate_retry_phases() {
  reset(); ai_maker::BoardSd sd; prepare(sd);
  sd_test_fat::api.unmount_ok = false; sd_test_fat::api.vfs_unregister_ok = false;
  check(!sd.release() && !sd.filesystemMounted() && sd_test_fat::api.card_consumed, "unmount error consumes card pointer");
  check(!sd.release() && hw.resets.empty(), "VFS retry failure keeps GPIO ownership");
  check(sd_test_fat::api.unmounts == 1 && sd_test_fat::api.double_unmounts == 0 &&
      sd_test_fat::api.fat_unregisters == 1 && sd_test_fat::api.vfs_unregisters == 1, "retry uses VFS phases, never freed card");
  sd_test_fat::api.vfs_unregister_ok = true;
  check(sd.release() && !sd_test_fat::api.vfs_registered, "residual VFS route removed on retry");
  mount(sd); hw.deinit_ok = false;
  check(!sd.release() && hw.host && hw.resets.size() == 7, "ignored IDF deinit error cannot release GPIOs early");
  const auto unmounts = sd_test_fat::api.unmounts;
  hw.deinit_ok = true; check(sd.release() && !hw.host, "host phase retry");
  check(sd_test_fat::api.unmounts == unmounts && sd_test_fat::api.double_unmounts == 0, "host retry does not reuse card");
}
void failed_mount_rollback_cannot_abandon_live_or_unknown_host() {
  for (bool failed_state_query : {false, true}) {
    reset(); ai_maker::BoardSd sd;
    sd_test_fat::api.partial_mount_failure = true; hw.deinit_ok = false;
    sd_test_fat::api.after_mount_failure = [failed_state_query] { if (failed_state_query) hw.state_ok = false; };
    const auto result = sd.mount({});
    check(result.error == "SD_CLEANUP_FAILED" && !result.cleanup_ok && !result.filesystem_mounted,
        "failed helper rollback reports retained cleanup fault");
    check(hw.host && hw.resets.empty() && hw.deinit_calls == 2,
        "helper deinit failure is explicitly retried before any GPIO reset");
    check(sd_test_fat::api.unmounts == 0 && sd_test_fat::api.fat_unregisters == 0 && sd_test_fat::api.vfs_unregisters == 0,
        "failed mount never unregisters a VFS route it did not own");
    hw.state_ok = hw.deinit_ok = true;
    check(sd.release() && !hw.host && hw.resets.size() == 7, "failed mount cleanup can later release every pin");
  }
}
}  // namespace
esp_err_t gpio_config(const gpio_config_t*) { return hw.detect_ok ? ESP_OK : ESP_FAIL; }
int gpio_get_level(gpio_num_t) { return hw.cd; }
esp_err_t gpio_reset_pin(gpio_num_t pin) { hw.resets.push_back(pin); return pin == hw.reset_bad ? ESP_FAIL : ESP_OK; }
esp_err_t sdmmc_host_get_state(sdmmc_host_state_t* state) { state->host_initialized = hw.host; return hw.state_ok ? ESP_OK : ESP_FAIL; }
esp_err_t sdmmc_host_init() { ++hw.host_calls; if (!hw.host_ok) return ESP_FAIL; hw.host = true; return ESP_OK; }
esp_err_t sdmmc_host_init_slot(int, const sdmmc_slot_config_t*) { return hw.slot_ok ? ESP_OK : ESP_FAIL; }
esp_err_t sdmmc_card_init(const sdmmc_host_t*, sdmmc_card_t* card) { ++hw.card_calls; *card = {}; card->is_mem = true; card->csd.capacity = 65536; card->csd.sector_size = 512; return hw.card_ok ? ESP_OK : ESP_FAIL; }
esp_err_t sdmmc_host_deinit() { ++hw.deinit_calls; if (!hw.deinit_ok) return ESP_FAIL; hw.host = false; return ESP_OK; }
esp_err_t sdmmc_read_sectors(sdmmc_card_t*, void* bytes, size_t, size_t count) { ++hw.reads; for (size_t i = 0; i < count * 512; ++i) static_cast<char*>(bytes)[i] = static_cast<char>(i & 255); return hw.read_ok ? ESP_OK : ESP_FAIL; }
void* heap_caps_malloc(size_t count, unsigned) { return hw.allocation_ok ? std::malloc(count) : nullptr; }
void heap_caps_free(void* bytes) { std::free(bytes); }
int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> cases = {
    {"explicit nonformatting mount", mount_is_explicit_nonformatting_and_owns_pins},
    {"mount failures", mount_failure_missing_card_and_external_host_never_format},
    {"bounded owned paths", paths_are_bounded_and_writes_require_new_owned_directory},
    {"binary/empty roundtrip", file_roundtrip_crc_empty_and_exclusive_create},
    {"upload sequence/CRC", upload_order_limits_crc_and_partial_retention},
    {"write/sync/unmount faults", short_write_sync_close_and_unmount_failures_are_visible},
    {"release close retry", release_upload_close_failure_retains_mount_until_retry},
    {"read/removal faults", read_failures_bounds_and_card_removal_prevent_false_success},
    {"write removal/root conflict", write_removal_faults_upload_and_directory_conflicts_never_overwrite},
    {"bounded directory pages", directory_pagination_and_scan_bound},
    {"sticky observed removal", observed_removal_is_sticky_until_fresh_mount},
    {"replacement-card flush quarantine", removed_upload_cleanup_cannot_flush_to_replacement_card},
    {"partial unmount/host phases", partial_unmount_and_host_deinit_have_separate_retry_phases},
    {"failed mount rollback ownership", failed_mount_rollback_cannot_abandon_live_or_unknown_host}};
  unsigned failures = 0;
  for (const auto& c : cases) try { c.second(); std::cout << "PASS " << c.first << '\n'; }
    catch (const std::exception& e) { ++failures; std::cerr << "FAIL " << c.first << ": " << e.what() << '\n'; }
  std::cout << cases.size() << " SD file HAL groups, " << failures << " failures; in-memory filesystem only\n";
  return failures ? 1 : 0;
}
