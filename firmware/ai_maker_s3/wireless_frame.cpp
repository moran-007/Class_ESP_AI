#include "wireless_frame.h"
#include <algorithm>
#include <cstring>

namespace ai_maker {
namespace {
void put(std::vector<uint8_t>& bytes, uint64_t value, size_t count) {
  for (size_t i = 0; i < count; ++i) bytes.push_back(static_cast<uint8_t>(value >> (8 * i)));
}
uint64_t get(const uint8_t* bytes, size_t count) {
  uint64_t value = 0;
  for (size_t i = 0; i < count; ++i) value |= static_cast<uint64_t>(bytes[i]) << (8 * i);
  return value;
}
uint8_t wireVersion(size_t payload_bytes) {
  if (payload_bytes == kWirelessPayloadBytes) return 1;
  return payload_bytes == kWirelessLanPayloadBytes ? 2 : 0;
}
bool sameStream(const WirelessFrame& a, const WirelessFrame& b) {
  return a.type == b.type && a.nonce == b.nonce && a.target_nonce == b.target_nonce &&
         a.payload_bytes == b.payload_bytes;
}
bool validShape(const WirelessFrame& f) {
  if (!wireVersion(f.payload_bytes)) return false;
  const bool presence = f.type == WirelessFrameType::Probe || f.type == WirelessFrameType::ProbeAck;
  const bool control = presence || f.type == WirelessFrameType::Hello || f.type == WirelessFrameType::HelloAck;
  const bool unbound = f.type == WirelessFrameType::Hello || f.type == WirelessFrameType::Probe;
  const bool event = f.type == WirelessFrameType::Event;
  if (f.type != WirelessFrameType::Request && f.type != WirelessFrameType::Response && !control && !event) return false;
  if (!f.nonce || !f.sequence || f.total > kWirelessMaxBytes ||
      (control ? f.total != 0 : f.total == 0) ||
      (unbound ? f.target_nonce != 0 : f.target_nonce == 0) ||
      (presence && f.crc != 0) || (event && f.total > 512)) return false;
  const size_t count = std::max<size_t>(1, (f.total + f.payload_bytes - 1) / f.payload_bytes);
  if (f.count != count || f.index >= f.count) return false;
  const size_t offset = static_cast<size_t>(f.index) * f.payload_bytes;
  return f.payload.size() == std::min(f.payload_bytes, static_cast<size_t>(f.total) - offset);
}
}
uint32_t wirelessCrc32(const std::string& text) {
  uint32_t crc = 0xffffffffU;
  for (unsigned char c : text) {
    crc ^= c;
    for (int bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xedb88320U & (0U - (crc & 1U)));
  }
  return ~crc;
}
bool encodeWirelessMessage(WirelessFrameType type, uint64_t nonce, uint64_t target_nonce, uint32_t sequence,
                           const std::string& text, std::vector<WirelessDatagram>& packets, std::string& error,
                           size_t payload_bytes) {
  packets.clear();
  const uint8_t version = wireVersion(payload_bytes);
  if (!version) { error = "invalid_payload_size"; return false; }
  WirelessFrame shape;
  shape.type = type; shape.nonce = nonce; shape.target_nonce = target_nonce; shape.sequence = sequence;
  shape.payload_bytes = payload_bytes;
  if (text.size() > kWirelessMaxBytes) { error = "message_too_large"; return false; }
  shape.total = static_cast<uint16_t>(text.size());
  shape.count = static_cast<uint8_t>(std::max<size_t>(1, (text.size() + payload_bytes - 1) / payload_bytes));
  shape.payload = text.substr(0, payload_bytes);
  if (!validShape(shape)) { error = "invalid_frame_shape"; return false; }
  const uint32_t crc = wirelessCrc32(text);
  for (uint8_t index = 0; index < shape.count; ++index) {
    WirelessDatagram packet{'A', 'M', 'W', '1', version, static_cast<uint8_t>(type), index, shape.count};
    put(packet, nonce, 8); put(packet, target_nonce, 8); put(packet, sequence, 4); put(packet, text.size(), 2); put(packet, crc, 4);
    const size_t offset = static_cast<size_t>(index) * payload_bytes;
    const size_t bytes = std::min(payload_bytes, text.size() - offset);
    packet.insert(packet.end(), text.begin() + offset, text.begin() + offset + bytes);
    packets.push_back(std::move(packet));
  }
  error.clear(); return true;
}
bool decodeWirelessFrame(const uint8_t* data, size_t bytes, WirelessFrame& frame, std::string& error,
                         size_t payload_bytes) {
  const uint8_t version = wireVersion(payload_bytes);
  if (!version || !data || bytes < kWirelessHeaderBytes || bytes > kWirelessHeaderBytes + payload_bytes ||
      std::memcmp(data, "AMW1", 4) || data[4] != version) { error = "invalid_header"; return false; }
  WirelessFrame next;
  next.payload_bytes = payload_bytes;
  next.type = static_cast<WirelessFrameType>(data[5]); next.index = data[6]; next.count = data[7];
  next.nonce = get(data + 8, 8); next.target_nonce = get(data + 16, 8);
  next.sequence = static_cast<uint32_t>(get(data + 24, 4)); next.total = static_cast<uint16_t>(get(data + 28, 2));
  next.crc = static_cast<uint32_t>(get(data + 30, 4));
  next.payload.assign(reinterpret_cast<const char*>(data + kWirelessHeaderBytes), bytes - kWirelessHeaderBytes);
  if (!validShape(next)) { error = "invalid_fragment_shape"; return false; }
  frame = std::move(next); error.clear(); return true;
}
void WirelessReassembler::reset() {
  active_ = has_stream_ = blocked_ = false; received_ = 0; seen_.fill(false); first_ = {};
}
WirelessAssemblyResult WirelessReassembler::accept(const WirelessFrame& frame, uint32_t now_ms,
                                                   std::string& complete, std::string& error) {
  error.clear();
  if (!validShape(frame)) { error = "invalid_fragment_shape"; return WirelessAssemblyResult::Rejected; }
  if (has_stream_ && !sameStream(first_, frame)) {
    error = "assembly_stream_mismatch"; return WirelessAssemblyResult::Rejected;
  }
  if (has_stream_ && frame.sequence < first_.sequence) {
    error = "assembly_stale_sequence"; return WirelessAssemblyResult::Rejected;
  }
  if (!has_stream_ || frame.sequence > first_.sequence) {
    // Advancing the high-water mark retires every lower sequence permanently,
    // even if none of those requests ever reached execution/replay.commit().
    first_ = frame; has_stream_ = true; active_ = false; blocked_ = false;
  }
  if (active_ && static_cast<uint32_t>(now_ms - started_) >= kWirelessAssemblyMs) {
    active_ = false; blocked_ = true;
  }
  if (blocked_) { error = "assembly_invalidated"; return WirelessAssemblyResult::Rejected; }
  if (!active_) {
    started_ = now_ms; received_ = 0; seen_.fill(false); active_ = true;
  }
  if (frame.total != first_.total || frame.count != first_.count || frame.crc != first_.crc) {
    active_ = false; blocked_ = true;
    error = "fragment_metadata_mismatch"; return WirelessAssemblyResult::Rejected;
  }
  const size_t offset = static_cast<size_t>(frame.index) * frame.payload_bytes;
  if (seen_[frame.index]) {
    if (std::equal(frame.payload.begin(), frame.payload.end(), data_.begin() + offset)) return WirelessAssemblyResult::Duplicate;
    blocked_ = true; active_ = false;
    error = "conflicting_duplicate"; return WirelessAssemblyResult::Rejected;
  }
  std::copy(frame.payload.begin(), frame.payload.end(), data_.begin() + offset);
  seen_[frame.index] = true;
  if (++received_ != frame.count) return WirelessAssemblyResult::Incomplete;
  complete.assign(data_.data(), frame.total);
  active_ = false;
  if (wirelessCrc32(complete) != frame.crc) {
    blocked_ = true; complete.clear();
    error = "crc_mismatch"; return WirelessAssemblyResult::Rejected;
  }
  return WirelessAssemblyResult::Complete;
}
bool WirelessReplayWindow::selectPeer(uint64_t nonce) {
  if (!nonce) return false;
  if (nonce == current_) return true;
  for (size_t i = 0; i < count_; ++i) if (boots_[i] == nonce) return false;
  if (count_ == boots_.size()) return false;
  boots_[count_++] = nonce; current_ = nonce; sequence_ = 0;
  return true;
}
bool WirelessReplayWindow::selectRequestPeer(const WirelessFrame& frame, uint64_t local_nonce) {
  if (frame.type != WirelessFrameType::Request || !local_nonce || frame.target_nonce != local_nonce || !frame.sequence) return false;
  return selectPeer(frame.nonce);
}
WirelessReplayResult WirelessReplayWindow::inspect(uint64_t nonce, uint32_t sequence) const {
  if (!sequence || nonce != current_ || sequence < sequence_) return WirelessReplayResult::Stale;
  return sequence == sequence_ ? WirelessReplayResult::Duplicate : WirelessReplayResult::Fresh;
}
}  // namespace ai_maker
