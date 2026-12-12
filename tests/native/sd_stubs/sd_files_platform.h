#pragma once
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <vector>
namespace sd_file_io {
struct Info { bool directory = false; uint64_t size = 0; };
enum Status { Ok, NotFound, Exists, Failure };
struct Node { bool directory = false; std::string data; };
struct Handle { std::string path; uint32_t position = 0; };
struct Listing { std::vector<std::string> names; size_t position = 0; };
struct Api {
  std::map<std::string, Node> nodes;
  std::map<int, Handle> files;
  std::map<uintptr_t, Listing> directories;
  int next_fd = 10;
  uintptr_t next_directory = 1;
  bool info_ok = true, mkdir_ok = true, open_ok = true, write_ok = true;
  bool read_ok = true, seek_ok = true, sync_ok = true, close_ok = true;
  bool next_ok = true, close_directory_ok = true, short_write = false, short_read = false;
  unsigned writes = 0, reads = 0, syncs = 0, closes = 0, directory_creates = 0, exclusive_creates = 0;
  std::function<void()> after_io;
  std::function<bool()> metadata_transaction;
};
extern Api api;
void reset();
int info(const std::string&, Info&);
int makeDirectory(const std::string&);
int openExclusive(const std::string&, int&);
int openRead(const std::string&, int&);
bool write(int, const char*, size_t, size_t&);
bool read(int, char*, size_t, size_t&);
bool seek(int, uint32_t);
bool sync(int);
bool close(int);
void* openDirectory(const std::string&);
int next(void*, std::string&);
bool closeDirectory(void*);
}  // namespace sd_file_io
