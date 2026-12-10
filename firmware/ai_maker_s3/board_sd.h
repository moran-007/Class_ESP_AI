#pragma once
#include "sd_types.h"
#include "sd_file_types.h"
#include <array>

namespace ai_maker {

// The probe is read-only; mounted file access is confined to test directories.
// The hardware adapter owns this object and its GPIO leases for its lifetime.
class BoardSd {
 public:
  BoardSd() = default;
  BoardSd(const BoardSd&) = delete;
  BoardSd& operator=(const BoardSd&) = delete;
  ~BoardSd();
  SdSnapshot probe(const SdSpec& spec);
  SdSnapshot mount(const SdSpec& spec);
  bool filesystemMounted() const { return mounted_; }
  SdFileResult createDirectory(const std::string& name);
  SdFileResult uploadBegin(const std::string& path, uint32_t bytes, uint32_t crc32);
  SdFileResult uploadChunk(uint32_t offset, const std::string& data);
  SdFileResult uploadCommit();
  SdFileResult uploadAbort();
  SdFileResult readFile(const std::string& path, uint32_t offset, uint32_t bytes);
  SdFileResult listFiles(const std::string& path, uint32_t offset, uint32_t limit);
  // Failed cleanup retains ownership; a later call may safely retry it.
  bool release();

 private:
  bool host_owned_ = false;
  std::array<int, 7> owned_pins_{{-1, -1, -1, -1, -1, -1, -1}};
  bool mounted_ = false;
  bool vfs_cleanup_pending_ = false;
  mutable bool removal_latched_ = false;
  void* filesystem_card_ = nullptr;
  SdSpec mounted_spec_;
  std::vector<std::string> writable_directories_;
  int upload_fd_ = -1;
  std::string upload_path_;
  uint32_t upload_expected_ = 0, upload_crc_expected_ = 0;
  uint32_t upload_written_ = 0, upload_crc_ = 0xffffffffU;
  bool upload_fault_ = false;
  bool releaseFiles();
  const char* fileReady() const;
};

}  // namespace ai_maker
