#include "sd_files_platform.h"
#include <algorithm>
#include <cstring>
namespace sd_file_io {
Api api;
void reset() { api = {}; api.nodes["/sdcard"] = {true, ""}; }
int info(const std::string& path, Info& out) {
  if (!api.info_ok) return Failure;
  const auto it = api.nodes.find(path); if (it == api.nodes.end()) return NotFound;
  out.directory = it->second.directory; out.size = it->second.data.size(); return Ok;
}
int makeDirectory(const std::string& path) {
  ++api.directory_creates;
  if (!api.mkdir_ok) return Failure;
  if (api.nodes.count(path)) return Exists;
  const auto parent = api.nodes.find(path.substr(0, path.rfind('/')));
  if (parent == api.nodes.end() || !parent->second.directory) return Failure;
  api.nodes[path] = {true, ""}; return Ok;
}
int openExclusive(const std::string& path, int& fd) {
  ++api.exclusive_creates;
  if (api.nodes.count(path)) return Exists;
  if (!api.open_ok) return Failure;
  const auto parent = api.nodes.find(path.substr(0, path.rfind('/')));
  if (parent == api.nodes.end() || !parent->second.directory) return Failure;
  api.nodes[path] = {false, ""}; fd = api.next_fd++; api.files[fd] = {path, 0}; return Ok;
}
int openRead(const std::string& path, int& fd) {
  if (!api.open_ok) return Failure;
  const auto found = api.nodes.find(path);
  if (found == api.nodes.end() || found->second.directory) return NotFound;
  fd = api.next_fd++; api.files[fd] = {path, 0}; return Ok;
}
bool write(int fd, const char* data, size_t size, size_t& count) {
  ++api.writes; count = 0;
  auto it = api.files.find(fd);
  if (it == api.files.end() || !api.write_ok) return false;
  count = api.short_write && size ? size - 1 : size;
  auto& bytes = api.nodes[it->second.path].data;
  bytes.append(data, count); it->second.position += static_cast<uint32_t>(count);
  if (api.after_io) api.after_io();
  return true;
}
bool read(int fd, char* data, size_t size, size_t& count) {
  ++api.reads; count = 0;
  auto it = api.files.find(fd);
  if (it == api.files.end() || !api.read_ok) return false;
  const auto& bytes = api.nodes[it->second.path].data;
  count = std::min<size_t>(size, bytes.size() - it->second.position);
  if (api.short_read && count) --count;
  if (count) std::memcpy(data, bytes.data() + it->second.position, count);
  it->second.position += static_cast<uint32_t>(count);
  if (api.after_io) api.after_io();
  return true;
}
bool seek(int fd, uint32_t offset) {
  auto it = api.files.find(fd); if (it == api.files.end() || !api.seek_ok) return false;
  it->second.position = offset; return true;
}
bool sync(int fd) {
  ++api.syncs;
  return api.files.count(fd) && api.sync_ok && (!api.metadata_transaction || api.metadata_transaction());
}
bool close(int fd) {
  ++api.closes;
  const bool existed = api.files.erase(fd) != 0;
  return existed && api.close_ok && (!api.metadata_transaction || api.metadata_transaction());
}
void* openDirectory(const std::string& path) {
  const auto found = api.nodes.find(path);
  if (!api.open_ok || found == api.nodes.end() || !found->second.directory) return nullptr;
  Listing listing; listing.names = {".", ".."};
  const auto prefix = path + "/";
  for (const auto& pair : api.nodes) if (pair.first.compare(0, prefix.size(), prefix) == 0) {
    const auto tail = pair.first.substr(prefix.size());
    if (tail.find('/') == std::string::npos) listing.names.push_back(tail);
  }
  const uintptr_t id = api.next_directory++; api.directories[id] = listing;
  return reinterpret_cast<void*>(id);
}
int next(void* directory, std::string& name) {
  auto it = api.directories.find(reinterpret_cast<uintptr_t>(directory));
  if (it == api.directories.end() || !api.next_ok) return -1;
  if (it->second.position == it->second.names.size()) return 0;
  name = it->second.names[it->second.position++]; return 1;
}
bool closeDirectory(void* directory) {
  const bool existed = api.directories.erase(reinterpret_cast<uintptr_t>(directory)) != 0;
  return existed && api.close_directory_ok;
}
}  // namespace sd_file_io
