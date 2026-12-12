#pragma once
#include <cstdint>
#include <limits>

namespace ai_maker {
constexpr uint32_t kWirelessProbeIntervalMs = 1000;
constexpr uint32_t kWirelessProbeReplyMs = 600;
constexpr uint32_t kWirelessPeerTimeoutMs = 4000;
constexpr uint32_t kWirelessTrafficMs = 150;

// Shared authenticated peer addressing fact, separate from presence clocks and
// application replay. A handshake fences off probes allocated before it.
class WirePeerEpoch {
 public:
  bool confirmHandshake(uint64_t nonce, uint32_t last_probe_sequence);
  bool confirmProbe(uint64_t nonce, uint32_t sequence);
  uint64_t nonce() const { return nonce_; }
 private:
  uint64_t nonce_ = 0;
  uint32_t floor_ = 0;
};

// Independent authenticated challenge/response state. No application request,
// peer epoch, reassembly or replay state belongs here. Call acceptAck only after
// source filtering, HMAC verification and canonical control-frame decoding.
class WirelessPresence {
 public:
  // A smaller limit is useful for proving exhaustion without wrapping a boot's
  // sequence. Production uses the complete uint32_t range.
  explicit WirelessPresence(uint32_t sequence_limit = std::numeric_limits<uint32_t>::max())
      : sequence_limit_(sequence_limit) {}
  void reset(uint64_t local_nonce);
  void setReady(bool ready, uint32_t now_ms);
  bool nextProbe(uint32_t now_ms, uint32_t& sequence);
  bool acceptAck(uint64_t source_nonce, uint64_t target_nonce, uint32_t sequence, uint32_t now_ms);
  bool connected(uint32_t now_ms) const;
  bool lastSeenAge(uint32_t now_ms, uint32_t& age_ms) const;
  bool exhausted() const { return sequence_ == sequence_limit_; }
 private:
  void expire(uint32_t now_ms);
  const uint32_t sequence_limit_;
  uint64_t local_nonce_ = 0;
  uint32_t sequence_ = 0, pending_sequence_ = 0, pending_since_ = 0;
  uint32_t last_probe_ = 0, last_seen_ = 0;
  bool ready_ = false, probed_ = false, seen_ = false, connected_ = false;
};
}  // namespace ai_maker
