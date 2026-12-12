#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace ai_maker {
constexpr size_t kWirelessMaxBytes = 4096;
constexpr size_t kWirelessPayloadBytes = 200;
constexpr size_t kWirelessLanPayloadBytes = 1400;
constexpr size_t kWirelessHeaderBytes = 34;
constexpr size_t kWirelessTagBytes = 16;
constexpr size_t kWirelessDatagramBytes = kWirelessHeaderBytes + kWirelessPayloadBytes + kWirelessTagBytes;
constexpr size_t kWirelessLanDatagramBytes = kWirelessHeaderBytes + kWirelessLanPayloadBytes + kWirelessTagBytes;
constexpr size_t kWirelessFragments = (kWirelessMaxBytes + kWirelessPayloadBytes - 1) / kWirelessPayloadBytes;
constexpr uint32_t kWirelessAssemblyMs = 750;
enum class WirelessFrameType : uint8_t { Request = 1, Response = 2, Hello = 3, HelloAck = 4, Probe = 5, ProbeAck = 6, Event = 7 };
using WirelessDatagram = std::vector<uint8_t>;
struct WirelessFrame {
  WirelessFrameType type = WirelessFrameType::Request;
  uint64_t nonce = 0, target_nonce = 0;
  uint32_t sequence = 0, crc = 0;
  uint16_t total = 0;
  uint8_t index = 0, count = 0;
  size_t payload_bytes = kWirelessPayloadBytes;  // Local codec metadata, not an extra wire field.
  std::string payload;
};

uint32_t wirelessCrc32(const std::string& text);
// Codec contains no crypto. BoardWireless appends/verifies the 16-byte HMAC tag
// before any decoded datagram reaches the reassembler.
// Select 200-byte/v1 ESP-NOW or 1400-byte/v2 LAN explicitly; modes do not mix.
bool encodeWirelessMessage(WirelessFrameType type, uint64_t nonce, uint64_t target_nonce, uint32_t sequence,
                           const std::string& text, std::vector<WirelessDatagram>& packets, std::string& error,
                           size_t payload_bytes = kWirelessPayloadBytes);
bool decodeWirelessFrame(const uint8_t* data, size_t bytes, WirelessFrame& frame, std::string& error,
                         size_t payload_bytes = kWirelessPayloadBytes);
enum class WirelessAssemblyResult { Incomplete, Complete, Duplicate, Rejected };
class WirelessReassembler {
 public:
  // One (source nonce, target nonce, type, payload size) stream per reset. Sequence only moves
  // forward, including incomplete messages; callers explicitly reset on a new
  // authenticated peer boot. Completed same-sequence duplicates may reassemble.
  WirelessAssemblyResult accept(const WirelessFrame& frame, uint32_t now_ms, std::string& complete, std::string& error);
  void reset();
 private:
  WirelessFrame first_;
  bool active_ = false, has_stream_ = false, blocked_ = false;
  uint32_t started_ = 0;
  size_t received_ = 0;
  std::array<bool, kWirelessFragments> seen_{};
  std::array<char, kWirelessMaxBytes> data_{};
};

enum class WirelessReplayResult { Fresh, Duplicate, Stale };
// A slave boot accepts at most 16 distinct master boots. Retired master nonces
// never become current again; rebooting the slave changes its target nonce.
class WirelessReplayWindow {
 public:
  bool selectPeer(uint64_t nonce);
  // Call only after fragment authentication. Greetings cannot select a master;
  // changing the epoch requires a request bound to this slave's current boot.
  bool selectRequestPeer(const WirelessFrame& frame, uint64_t local_nonce);
  WirelessReplayResult inspect(uint64_t nonce, uint32_t sequence) const;
  void commit(uint32_t sequence) { sequence_ = sequence; }
 private:
  std::array<uint64_t, 16> boots_{};
  size_t count_ = 0;
  uint64_t current_ = 0;
  uint32_t sequence_ = 0;
};
}  // namespace ai_maker
