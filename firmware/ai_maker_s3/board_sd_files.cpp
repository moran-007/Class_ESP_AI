#include "board_sd.h"
#include <driver/gpio.h>
#include <driver/sdmmc_host.h>
#include <esp_heap_caps.h>
#include <esp_vfs_fat.h>
#include <esp_vfs.h>
#include <sdmmc_cmd.h>
#include <algorithm>
#include <cstring>

#ifdef AI_MAKER_SD_FILES_TEST_PLATFORM
#include <sd_files_platform.h>
#else
#include <cerrno>
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
namespace sd_file_io {
struct Info { bool directory = false; uint64_t size = 0; };
enum Status { Ok, NotFound, Exists, Failure };
int status() { return errno == ENOENT ? NotFound : errno == EEXIST ? Exists : Failure; }
int info(const std::string& path, Info& out) {
  struct stat value{};
  if (::stat(path.c_str(), &value) != 0) return status();
  if (value.st_size < 0) return Failure;
  out.directory = S_ISDIR(value.st_mode); out.size = static_cast<uint64_t>(value.st_size); return Ok;
}
int makeDirectory(const std::string& path) { return ::mkdir(path.c_str(), 0755) == 0 ? Ok : status(); }
int openExclusive(const std::string& path, int& fd) {
  fd = ::open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL, 0644); return fd >= 0 ? Ok : status();
}
int openRead(const std::string& path, int& fd) { fd = ::open(path.c_str(), O_RDONLY); return fd >= 0 ? Ok : status(); }
bool write(int fd, const char* data, size_t size, size_t& count) {
  const auto result = ::write(fd, data, size); count = result > 0 ? static_cast<size_t>(result) : 0;
  return result >= 0;
}
bool read(int fd, char* data, size_t size, size_t& count) {
  const auto result = ::read(fd, data, size); count = result > 0 ? static_cast<size_t>(result) : 0;
  return result >= 0;
}
bool seek(int fd, uint32_t offset) { return ::lseek(fd, offset, SEEK_SET) == static_cast<off_t>(offset); }
bool sync(int fd) { return ::fsync(fd) == 0; }
bool close(int fd) { return ::close(fd) == 0; }
void* openDirectory(const std::string& path) { return ::opendir(path.c_str()); }
int next(void* directory, std::string& name) {
  errno = 0;
  const auto* entry = ::readdir(static_cast<DIR*>(directory));
  if (!entry) return errno == 0 ? 0 : -1;
  name = entry->d_name; return 1;
}
bool closeDirectory(void* directory) { return ::closedir(static_cast<DIR*>(directory)) == 0; }
}  // namespace sd_file_io
#endif

#ifndef AI_MAKER_RGB_PIN
#define AI_MAKER_RGB_PIN 48
#endif
namespace ai_maker {
namespace {
constexpr const char* kMount = "/sdcard";
constexpr const char* kRoot = "/ai_maker_test";
constexpr size_t kMaxDirectories = 8, kMaxScan = 256;
SdFileResult failure(const char* error) { SdFileResult r; r.error = error; return r; }
SdFileResult success(const std::string& path = "") { SdFileResult r; r.ok = true; r.path = path; return r; }
uint32_t crcStep(uint32_t crc, const char* bytes, size_t size) {
  for (size_t i = 0; i < size; ++i) {
    crc ^= static_cast<uint8_t>(bytes[i]);
    for (unsigned n = 0; n < 8; ++n) crc = (crc >> 1) ^ ((crc & 1U) ? 0xedb88320U : 0U);
  }
  return crc;
}
bool runName(const std::string& value) {
  if (value.size() < 16 || value.size() > 32) return false;
  for (char c : value) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
  return true;
}
bool filename(const std::string& value) {
  const auto alnum = [](char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'); };
  if (value.empty() || value.size() > 64 || !alnum(value[0]) || value.find("..") != std::string::npos) return false;
  for (char c : value) if (!alnum(c) && c != '_' && c != '-' && c != '.') return false;
  return true;
}
bool directoryPath(const std::string& path) {
  const std::string prefix = std::string(kRoot) + "/";
  return path.compare(0, prefix.size(), prefix) == 0 && runName(path.substr(prefix.size()));
}
bool filePath(const std::string& path, std::string& directory) {
  const auto slash = path.rfind('/');
  if (slash == std::string::npos) return false;
  directory = path.substr(0, slash);
  return directoryPath(directory) && filename(path.substr(slash + 1));
}
bool validPin(int pin) {
  return ((pin >= 1 && pin <= 21) || (pin >= 38 && pin <= 48)) && pin != 3 && pin != 19 && pin != 20 &&
      pin != 43 && pin != 44 && pin != 45 && pin != 46 && pin != AI_MAKER_RGB_PIN;
}
bool valid(const SdSpec& s) {
  if (s.frequency_khz < 400 || s.frequency_khz > 20000) return false;
  const int pins[] = {s.clk, s.cmd, s.d0, s.d1, s.d2, s.d3, s.cd};
  for (size_t i = 0; i < 7; ++i) {
    if (i == 6 && pins[i] == -1) continue;
    if (!validPin(pins[i])) return false;
    for (size_t j = 0; j < i; ++j) if (pins[i] == pins[j]) return false;
  }
  return true;
}
std::string absolute(const std::string& path) { return std::string(kMount) + path; }
esp_err_t removedCardTransaction(int, sdmmc_command_t*) { return ESP_FAIL; }
}  // namespace

const char* BoardSd::fileReady() const {
  if (!mounted_) return "SD_NOT_MOUNTED";
  if (!removal_latched_ && mounted_spec_.cd >= 0 && gpio_get_level(static_cast<gpio_num_t>(mounted_spec_.cd)) != 0) {
    removal_latched_ = true;
    // FATFS keeps this same card pointer. Quarantine its transaction callback
    // before close/unmount can flush stale metadata onto a replacement card.
    // Do not restore it: only a fresh mount may establish a new card identity.
    if (filesystem_card_)
      static_cast<sdmmc_card_t*>(filesystem_card_)->host.do_transaction = &removedCardTransaction;
  }
  if (removal_latched_) return "NO_CARD";
  return nullptr;
}

bool BoardSd::releaseFiles() {
  if (mounted_) fileReady();  // Sample CD before any close/fsync cleanup.
  if (upload_fd_ >= 0) {
    // On removal, deliberately discard pending FAT writes. The quarantined
    // card callback rejects implicit writes inside f_close as well.
    const bool synced = removal_latched_ || sd_file_io::sync(upload_fd_);
    if (mounted_) fileReady();
    const bool closed = sd_file_io::close(upload_fd_);
    upload_fd_ = -1; upload_path_.clear();
    if ((!synced || !closed) && !removal_latched_) return false;
  }
  if (mounted_) {
    // In IDF 5.5.5 this call consumes card/context BEFORE unregistering VFS.
    // Its final error must never make us call it again with the freed pointer.
    const auto unmounted = esp_vfs_fat_sdcard_unmount(kMount, static_cast<sdmmc_card_t*>(filesystem_card_));
    mounted_ = false; filesystem_card_ = nullptr; writable_directories_.clear();
    sdmmc_host_state_t state{};
    if (sdmmc_host_get_state(&state) != ESP_OK) {
      host_owned_ = true; vfs_cleanup_pending_ = unmounted != ESP_OK; return false;
    }
    // IDF's unmount helper ignores the host deinit return value. Retry that
    // phase through release(), after all FAT/VFS state has been dismantled.
    host_owned_ = state.host_initialized;
    if (unmounted != ESP_OK) { vfs_cleanup_pending_ = true; return false; }
  }
  if (vfs_cleanup_pending_) {
    const auto fat = esp_vfs_fat_unregister_path(kMount);
    if (fat != ESP_OK) {
      // fat_unregister_path also consumes its context on failure. Remove a
      // residual VFS route directly; INVALID_STATE confirms it is absent.
      const auto vfs = esp_vfs_unregister(kMount);
      if (vfs != ESP_OK && vfs != ESP_ERR_INVALID_STATE) return false;
    }
    vfs_cleanup_pending_ = false;
  }
  return true;
}

SdSnapshot BoardSd::mount(const SdSpec& spec) {
  SdSnapshot result; result.tested = true;
  if (!release()) { result.cleanup_ok = false; result.filesystem_mounted = mounted_; result.error = "SD_CLEANUP_FAILED"; return result; }
  removal_latched_ = false;
  if (!valid(spec)) { result.error = "SD_INVALID_CONFIG"; return result; }
  sdmmc_host_state_t state{};
  if (sdmmc_host_get_state(&state) != ESP_OK || state.host_initialized) { result.error = "SD_HOST_FAILED"; return result; }
  const auto failed = [&](const char* error) {
    result.error = error; result.cleanup_ok = release(); result.filesystem_mounted = mounted_;
    if (!result.cleanup_ok) result.error = "SD_CLEANUP_FAILED";
    return result;
  };
  if (spec.cd >= 0) {
    gpio_config_t detect{}; detect.pin_bit_mask = uint64_t{1} << spec.cd; detect.mode = GPIO_MODE_INPUT;
    detect.pull_up_en = GPIO_PULLUP_ENABLE; detect.pull_down_en = GPIO_PULLDOWN_DISABLE; detect.intr_type = GPIO_INTR_DISABLE;
    owned_pins_[6] = spec.cd;
    if (gpio_config(&detect) != ESP_OK) return failed("SD_HOST_FAILED");
    result.present = gpio_get_level(static_cast<gpio_num_t>(spec.cd)) == 0 ? 1 : 0;
    if (!result.present) return failed("NO_CARD");
  }
  sdmmc_host_t host = SDMMC_HOST_DEFAULT(); host.flags = SDMMC_HOST_FLAG_4BIT | SDMMC_HOST_FLAG_DEINIT_ARG;
  host.max_freq_khz = spec.frequency_khz;
  sdmmc_slot_config_t slot = SDMMC_SLOT_CONFIG_DEFAULT();
  slot.clk = static_cast<gpio_num_t>(spec.clk); slot.cmd = static_cast<gpio_num_t>(spec.cmd);
  slot.d0 = static_cast<gpio_num_t>(spec.d0); slot.d1 = static_cast<gpio_num_t>(spec.d1);
  slot.d2 = static_cast<gpio_num_t>(spec.d2); slot.d3 = static_cast<gpio_num_t>(spec.d3);
  slot.d4 = slot.d5 = slot.d6 = slot.d7 = static_cast<gpio_num_t>(-1);
  slot.cd = slot.wp = static_cast<gpio_num_t>(-1); slot.width = 4; slot.flags = 0;
  const int bus[] = {spec.clk, spec.cmd, spec.d0, spec.d1, spec.d2, spec.d3};
  for (size_t i = 0; i < 6; ++i) owned_pins_[i] = bus[i];
  esp_vfs_fat_sdmmc_mount_config_t config{};
  config.format_if_mount_failed = false; config.max_files = 4; config.allocation_unit_size = 0;
  config.disk_status_check_enable = true;
  sdmmc_card_t* card = nullptr;
  if (esp_vfs_fat_sdmmc_mount(kMount, &host, &slot, &config, &card) != ESP_OK) {
    // The helper's failure rollback ignores deinit errors too. We verified
    // before the call that this global host was idle, so any remaining host
    // belongs to this attempt. Never reset its pins until deinit is confirmed.
    sdmmc_host_state_t remaining{};
    host_owned_ = sdmmc_host_get_state(&remaining) != ESP_OK || remaining.host_initialized;
    return failed("SD_MOUNT_FAILED");
  }
  mounted_ = true; filesystem_card_ = card; mounted_spec_ = spec;
  if (!card || !card->is_mem || card->csd.capacity <= 0 || card->csd.sector_size != 512) return failed("SD_INIT_FAILED");
  result.present = 1; result.initialized = true;
  result.capacity_bytes = static_cast<uint64_t>(card->csd.capacity) * 512;
  result.sector_size = 512; result.card_type = card->is_mmc ? "mmc" : "sd";
  auto* sector = static_cast<char*>(heap_caps_malloc(512, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL));
  if (!sector) return failed("DMA_ALLOCATION_FAILED");
  const bool read = sdmmc_read_sectors(card, sector, 0, 1) == ESP_OK;
  if (read) result.sector0_crc32 = crcStep(0xffffffffU, sector, 512) ^ 0xffffffffU;
  heap_caps_free(sector);
  if (!read || fileReady()) return failed("SD_IO_ERROR");
  result.read_ok = true; result.filesystem_mounted = true;
  return result;
}

SdFileResult BoardSd::createDirectory(const std::string& name) {
  if (const auto* error = fileReady()) return failure(error);
  if (!runName(name)) return failure("INVALID_ARGUMENT");
  if (writable_directories_.size() >= kMaxDirectories) return failure("SD_DIRECTORY_LIMIT");
  sd_file_io::Info root;
  const int state = sd_file_io::info(absolute(kRoot), root);
  if (state == sd_file_io::NotFound) {
    if (sd_file_io::makeDirectory(absolute(kRoot)) != sd_file_io::Ok) return failure("SD_IO_ERROR");
  } else if (state != sd_file_io::Ok || !root.directory) return failure("SD_IO_ERROR");
  if (const auto* error = fileReady()) return failure(error);
  const auto path = std::string(kRoot) + "/" + name;
  const int created = sd_file_io::makeDirectory(absolute(path));
  if (created == sd_file_io::Exists) return failure("FILE_EXISTS");
  if (created != sd_file_io::Ok) return failure("SD_IO_ERROR");
  writable_directories_.push_back(path); return success(path);
}

SdFileResult BoardSd::uploadBegin(const std::string& path, uint32_t bytes, uint32_t crc32) {
  if (const auto* error = fileReady()) return failure(error);
  std::string directory;
  if (!filePath(path, directory)) return failure("INVALID_ARGUMENT");
  if (std::find(writable_directories_.begin(), writable_directories_.end(), directory) == writable_directories_.end()) return failure("INVALID_ARGUMENT");
  if (bytes > kMaxSdFileBytes) return failure("SD_SIZE_MISMATCH");
  if (upload_fd_ >= 0) return failure("SD_UPLOAD_ACTIVE");
  int fd = -1;
  const int opened = sd_file_io::openExclusive(absolute(path), fd);
  if (opened == sd_file_io::Exists) return failure("FILE_EXISTS");
  if (opened != sd_file_io::Ok) return failure("SD_IO_ERROR");
  upload_fd_ = fd; upload_path_ = path; upload_expected_ = bytes; upload_crc_expected_ = crc32;
  upload_written_ = 0; upload_crc_ = 0xffffffffU; upload_fault_ = false;
  auto result = success(path); result.size = bytes; return result;
}

SdFileResult BoardSd::uploadChunk(uint32_t offset, const std::string& data) {
  if (const auto* error = fileReady()) return failure(error);
  if (upload_fd_ < 0) return failure("SD_UPLOAD_REQUIRED");
  if (upload_fault_) return failure("SD_IO_ERROR");
  if (offset != upload_written_) return failure("SD_OFFSET_MISMATCH");
  if (data.empty() || data.size() > kSdFileChunkBytes || data.size() > upload_expected_ - upload_written_) return failure("SD_SIZE_MISMATCH");
  size_t actual = 0;
  const bool written = sd_file_io::write(upload_fd_, data.data(), data.size(), actual);
  if (actual > data.size()) { upload_fault_ = true; return failure("SD_IO_ERROR"); }
  upload_crc_ = crcStep(upload_crc_, data.data(), actual); upload_written_ += static_cast<uint32_t>(actual);
  if (const auto* error = fileReady()) { upload_fault_ = true; return failure(error); }
  if (!written || actual != data.size()) { upload_fault_ = true; return failure("SD_IO_ERROR"); }
  auto result = success(upload_path_); result.offset = offset; result.next_offset = upload_written_; result.size = upload_expected_; return result;
}

SdFileResult BoardSd::uploadCommit() {
  if (const auto* error = fileReady()) return failure(error);
  if (upload_fd_ < 0) return failure("SD_UPLOAD_REQUIRED");
  if (upload_fault_) return failure("SD_IO_ERROR");
  if (upload_written_ != upload_expected_) return failure("SD_SIZE_MISMATCH");
  if ((upload_crc_ ^ 0xffffffffU) != upload_crc_expected_) { upload_fault_ = true; return failure("SD_CRC_MISMATCH"); }
  auto result = success(upload_path_); result.size = upload_written_; result.crc32 = upload_crc_ ^ 0xffffffffU;
  const bool synced = sd_file_io::sync(upload_fd_);
  fileReady();  // A removal during sync must quarantine f_close's writes.
  const bool closed = sd_file_io::close(upload_fd_); upload_fd_ = -1; upload_path_.clear();
  if (const auto* error = fileReady()) return failure(error);
  if (!synced || !closed) return failure("SD_IO_ERROR");
  return result;
}

SdFileResult BoardSd::uploadAbort() {
  if (const auto* error = fileReady()) return failure(error);
  if (upload_fd_ < 0) return success();
  auto result = success(upload_path_); result.size = upload_written_; result.next_offset = upload_written_; result.crc32 = upload_crc_ ^ 0xffffffffU;
  if (upload_fd_ >= 0) {
    const bool synced = sd_file_io::sync(upload_fd_);
    fileReady();
    const bool closed = sd_file_io::close(upload_fd_); upload_fd_ = -1; upload_path_.clear();
    if (const auto* error = fileReady()) return failure(error);
    if (!synced || !closed) return failure("SD_IO_ERROR");
  }
  // Partial files are intentionally retained; no existing entry is deleted.
  return result;
}

SdFileResult BoardSd::readFile(const std::string& path, uint32_t offset, uint32_t bytes) {
  if (const auto* error = fileReady()) return failure(error);
  std::string directory;
  if (!filePath(path, directory)) return failure("INVALID_ARGUMENT");
  if (!bytes || bytes > kSdFileChunkBytes) return failure("INVALID_ARGUMENT");
  sd_file_io::Info info;
  if (sd_file_io::info(absolute(path), info) != sd_file_io::Ok || info.directory) return failure("FILE_NOT_FOUND");
  if (info.size > kMaxSdFileBytes) return failure("SD_SIZE_MISMATCH");
  if (offset > info.size) return failure("INVALID_ARGUMENT");
  int fd = -1;
  if (sd_file_io::openRead(absolute(path), fd) != sd_file_io::Ok) return failure("SD_IO_ERROR");
  const auto expected = static_cast<uint32_t>(std::min<uint64_t>(bytes, info.size - offset));
  auto result = success(path); result.data.resize(expected); size_t actual = 0;
  const bool read = sd_file_io::seek(fd, offset) && sd_file_io::read(fd, result.data.data(), expected, actual);
  const bool closed = sd_file_io::close(fd);
  const auto* ready = fileReady();
  if (!read || actual != expected || !closed || ready) return failure("SD_IO_ERROR");
  result.offset = offset; result.next_offset = offset + expected; result.size = static_cast<uint32_t>(info.size);
  result.eof = result.next_offset == result.size; return result;
}

SdFileResult BoardSd::listFiles(const std::string& path, uint32_t offset, uint32_t limit) {
  if (const auto* error = fileReady()) return failure(error);
  if (!directoryPath(path)) return failure("INVALID_ARGUMENT");
  if (offset > kMaxScan || !limit || limit > 8) return failure("INVALID_ARGUMENT");
  void* directory = sd_file_io::openDirectory(absolute(path));
  if (!directory) return failure("FILE_NOT_FOUND");
  auto result = success(path); result.offset = offset;
  uint32_t seen = 0, scanned = 0; bool more = false, failed = false;
  std::string name;
  for (;;) {
    const int status = sd_file_io::next(directory, name);
    if (status == 0) break;
    if (status < 0 || ++scanned > kMaxScan * 2) { failed = true; break; }
    if (!filename(name)) continue;
    sd_file_io::Info info;
    if (sd_file_io::info(absolute(path + "/" + name), info) != sd_file_io::Ok || info.directory) continue;
    if (seen++ < offset) continue;
    if (result.entries.size() == limit) { more = true; break; }
    if (info.size > kMaxSdFileBytes) { failed = true; break; }
    result.entries.push_back({name, static_cast<uint32_t>(info.size), false});
  }
  const bool closed = sd_file_io::closeDirectory(directory);
  const auto* ready = fileReady();
  if (!closed || failed || ready) return failure("SD_IO_ERROR");
  result.next_offset = offset + static_cast<uint32_t>(result.entries.size()); result.eof = !more;
  if (result.next_offset > kMaxScan || (more && result.next_offset == kMaxScan)) return failure("SD_DIRECTORY_LIMIT");
  return result;
}
}  // namespace ai_maker
