#include "device_core.h"
#include <cstring>
#include <initializer_list>

namespace ai_maker {
namespace {
void fail(JsonDocument& reply, const char* code, const char* message) {
  reply["ok"] = false; reply["code"] = code; reply["message"] = message; reply.remove("data");
}
bool keys(JsonObjectConst args, std::initializer_list<const char*> names) {
  if (args.size() != names.size()) return false;
  for (const char* name : names) if (args[name].isNull()) return false;
  return true;
}
bool uint32(JsonVariantConst v) { return v.is<uint32_t>() && !v.is<bool>(); }
bool string(JsonVariantConst v, std::string& out, size_t maximum) {
  if (!v.is<const char*>()) return false;
  auto text = v.as<JsonString>();
  if (text.size() == 0 || text.size() > maximum || std::strlen(text.c_str()) != text.size()) return false;
  out.assign(text.c_str(), text.size()); return true;
}
bool runName(const std::string& value) {
  if (value.size() < 16 || value.size() > 32) return false;
  for (char c : value) if (!(c >= '0' && c <= '9') && !(c >= 'a' && c <= 'f')) return false;
  return true;
}
bool filename(const std::string& value) {
  const auto alnum = [](char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'); };
  if (value.empty() || value.size() > 64 || !alnum(value[0]) || value.find("..") != std::string::npos) return false;
  for (char c : value) if (!alnum(c) && c != '.' && c != '_' && c != '-') return false;
  return true;
}
bool path(const std::string& value, bool directory) {
  const std::string prefix = "/ai_maker_test/";
  if (value.compare(0, prefix.size(), prefix) != 0) return false;
  const auto slash = value.find('/', prefix.size());
  if (directory) return slash == std::string::npos && runName(value.substr(prefix.size()));
  return slash != std::string::npos && runName(value.substr(prefix.size(), slash - prefix.size())) && filename(value.substr(slash + 1));
}
}  // namespace

void DeviceCore::dispatchSdFiles(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!hardware_.sdFilesAvailable()) return fail(response, "UNSUPPORTED_CAPABILITY", "SD filesystem operations are unavailable");
  const bool begin = op == "sd.file.begin", write = op == "sd.file.write", commit = op == "sd.file.commit";
  const bool abort = op == "sd.file.abort", read = op == "sd.file.read", list = op == "sd.files.list";
  const bool directory = op == "sd.directory.create";
  if (!begin && !write && !commit && !abort && !read && !list && !directory)
    return fail(response, "UNSUPPORTED_OPERATION", "Unknown SD operation");
  if (!sd_claimed_ || !sd_report_.filesystem_mounted)
    return fail(response, "SD_NOT_MOUNTED", "Mount SD in the current session before file operations");
  SdFileResult result;
  std::string value, decoded;
  const uint32_t started = hardware_.monotonicMs();
  if (directory) {
    if (!keys(args, {"name"}) || !string(args["name"], value, 32) || !runName(value))
      return fail(response, "INVALID_ARGUMENT", "Test directory name must be 16..32 lowercase hexadecimal characters");
    result = hardware_.sdCreateDirectory(value);
  } else if (begin) {
    if (!keys(args, {"path", "bytes", "crc32"}) || !string(args["path"], value, 112) || !path(value, false) ||
        !uint32(args["bytes"]) || args["bytes"].as<uint32_t>() > kMaxSdFileBytes || !uint32(args["crc32"]))
      return fail(response, "INVALID_ARGUMENT", "New test files require a safe test path, bytes0..1MiB and uint32 CRC32");
    result = hardware_.sdUploadBegin(value, args["bytes"], args["crc32"]);
  } else if (write) {
    if (!keys(args, {"offset", "data"}) || !uint32(args["offset"]) || args["offset"].as<uint32_t>() > kMaxSdFileBytes ||
        !string(args["data"], value, 1024) || !decodePageBase64(value, decoded, kSdFileChunkBytes) || decoded.empty())
      return fail(response, "INVALID_ARGUMENT", "Upload chunk requires an exact offset and 1..768 base64 bytes");
    result = hardware_.sdUploadChunk(args["offset"], decoded);
  } else if (commit || abort) {
    if (!keys(args, {})) return fail(response, "INVALID_ARGUMENT", "Upload commit/abort takes no arguments");
    result = commit ? hardware_.sdUploadCommit() : hardware_.sdUploadAbort();
  } else if (read) {
    if (!keys(args, {"path", "offset", "bytes"}) || !string(args["path"], value, 112) || !path(value, false) ||
        !uint32(args["offset"]) || args["offset"].as<uint32_t>() > kMaxSdFileBytes || !uint32(args["bytes"]) ||
        args["bytes"].as<uint32_t>() < 1 || args["bytes"].as<uint32_t>() > kSdFileChunkBytes)
      return fail(response, "INVALID_ARGUMENT", "Test reads require a safe path, offset and bytes1..768");
    result = hardware_.sdReadFile(value, args["offset"], args["bytes"]);
  } else {
    if (!keys(args, {"path", "offset", "limit"}) || !string(args["path"], value, 48) || !path(value, true) ||
        !uint32(args["offset"]) || args["offset"].as<uint32_t>() > 256 || !uint32(args["limit"]) ||
        args["limit"].as<uint32_t>() < 1 || args["limit"].as<uint32_t>() > 8)
      return fail(response, "INVALID_ARGUMENT", "Test listing requires a directory path, offset0..256 and limit1..8");
    result = hardware_.sdListFiles(value, args["offset"], args["limit"]);
  }
  last_seen_ms_ += static_cast<uint32_t>(hardware_.monotonicMs() - started);
  if (!result.ok) return fail(response, result.error.empty() ? "SD_IO_ERROR" : result.error.c_str(), "SD file operation failed; existing files were not overwritten");
  if (result.size > kMaxSdFileBytes || (read && (result.data.size() > args["bytes"].as<uint32_t>() ||
      result.offset != args["offset"].as<uint32_t>() || result.offset > result.size ||
      result.data.size() > result.size - result.offset || result.eof != (result.offset + result.data.size() == result.size))) ||
      (list && (result.entries.size() > args["limit"].as<uint32_t>() || (!result.eof && result.next_offset > 256))))
    return fail(response, "HARDWARE_ERROR", "SD adapter returned an invalid bounded result");
  auto data = response["data"].as<JsonObject>();
  data["path"] = result.path;
  if (directory) return;
  if (list) {
    data["offset"] = args["offset"];
    if (result.eof) data["next_offset"] = nullptr;
    else data["next_offset"] = result.next_offset;
    auto entries = data["entries"].to<JsonArray>();
    for (const auto& e : result.entries) {
      auto item = entries.add<JsonObject>(); item["name"] = e.name; item["size"] = e.size; item["directory"] = e.directory;
    }
    return;
  }
  data["size"] = result.size;
  if (read) {
    data["offset"] = result.offset; data["bytes"] = result.data.size();
    data["data"] = encodePageBase64(result.data); data["eof"] = result.eof; return;
  }
  data["bytes"] = begin ? 0 : write ? static_cast<uint32_t>(decoded.size()) : commit ? result.size : result.next_offset;
  if (begin || write) data["next_offset"] = result.next_offset;
  if (commit) data["crc32"] = result.crc32;
}
}  // namespace ai_maker
