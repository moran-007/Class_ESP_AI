#include "wireless_events.h"
#include <ArduinoJson.h>
#include <cstring>
#include <limits>

namespace ai_maker {
namespace {
bool validName(const std::string& name) {
  const auto letter = [](char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); };
  if (name.empty() || name.size() > 32 || !letter(name[0])) return false;
  for (char c : name) if (!letter(c) && !(c >= '0' && c <= '9') && c != '_' && c != '.' && c != '-') return false;
  return true;
}
}
bool WirelessEvents::encode(const std::string& name, const std::string& data, std::string& envelope, std::string& error) {
  envelope.clear();
  if (!validName(name)) { error = "invalid_event_name"; return false; }
  JsonDocument document;
  if (data.empty() || data.size() > kWirelessMaxBytes ||
      deserializeJson(document, data, DeserializationOption::NestingLimit(24)) || !document.is<JsonObject>()) {
    error = "invalid_event_data"; return false;
  }
  if (measureJson(document) > kWirelessEventDataBytes) { error = "event_data_too_large"; return false; }
  JsonDocument output;
  output["name"] = name; output["data"].set(document.as<JsonObjectConst>());
  serializeJson(output, envelope);
  if (envelope.size() > kWirelessEventBytes) { envelope.clear(); error = "event_too_large"; return false; }
  error.clear(); return true;
}
bool WirelessEvents::accept(const WirelessFrame& frame, uint64_t local_nonce, uint32_t now_ms, std::string& error) {
  error.clear();
  if (frame.type != WirelessFrameType::Event || !local_nonce || frame.target_nonce != local_nonce) return false;
  if (!replay_.selectPeer(frame.nonce)) { error = "event_retired_peer_or_boot_limit"; return false; }
  if (peer_nonce_ != frame.nonce) { peer_nonce_ = frame.nonce; assembler_.reset(); }
  if (replay_.inspect(frame.nonce, frame.sequence) != WirelessReplayResult::Fresh) return false;
  std::string envelope;
  if (assembler_.accept(frame, now_ms, envelope, error) != WirelessAssemblyResult::Complete) return false;
  // Invalid authenticated messages also consume their sequence, so they cannot
  // be repaired into a different event after the first complete delivery.
  replay_.commit(frame.sequence);
  JsonDocument document;
  if (envelope.size() > kWirelessEventBytes ||
      deserializeJson(document, envelope, DeserializationOption::NestingLimit(24)) ||
      !document.is<JsonObject>() || document.size() != 2 || !document["name"].is<const char*>() ||
      !document["data"].is<JsonObject>()) { error = "invalid_event_envelope"; return false; }
  Event event;
  event.name = document["name"].as<std::string>();
  serializeJson(document["data"], event.data);
  std::string validated;
  if (!encode(event.name, event.data, validated, error)) return false;
  event.sequence = frame.sequence;
  if (queue_.size() == kWirelessEventQueueSize) {
    queue_.pop_front();
    if (dropped_ < std::numeric_limits<uint32_t>::max()) ++dropped_;
  }
  queue_.push_back(std::move(event));
  return true;
}
std::string WirelessEvents::read(const std::string& source, int limit) {
  if (limit < 1 || limit > 4) return "";
  JsonDocument document;
  auto items = document["events"].to<JsonArray>();
  while (limit-- && !queue_.empty()) {
    const auto& event = queue_.front();
    auto item = items.add<JsonObject>();
    item["name"] = event.name; item["source"] = source; item["sequence"] = event.sequence;
    JsonDocument data; deserializeJson(data, event.data);
    item["data"].set(data.as<JsonObjectConst>());
    queue_.pop_front();
  }
  document["dropped"] = dropped_; document["physical_verified"] = false;
  std::string output; serializeJson(document, output); return output;
}
}  // namespace ai_maker
