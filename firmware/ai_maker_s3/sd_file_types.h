#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace ai_maker {
constexpr uint32_t kMaxSdFileBytes = 1048576;
constexpr uint32_t kSdFileChunkBytes = 768;
struct SdFileEntry { std::string name; uint32_t size = 0; bool directory = false; };
struct SdFileResult {
  bool ok = false;
  std::string error, path, data;
  uint32_t size = 0, offset = 0, next_offset = 0, crc32 = 0;
  bool eof = false;
  std::vector<SdFileEntry> entries;
};
}  // namespace ai_maker
