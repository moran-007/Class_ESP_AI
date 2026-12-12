#include "wireless_presence.h"

namespace ai_maker {
bool WirePeerEpoch::confirmHandshake(uint64_t nonce, uint32_t last_probe_sequence) {
  if (!nonce) return false;
  nonce_ = nonce;
  if (last_probe_sequence > floor_) floor_ = last_probe_sequence;
  return true;
}
bool WirePeerEpoch::confirmProbe(uint64_t nonce, uint32_t sequence) {
  if (!nonce || !sequence || (nonce != nonce_ && sequence <= floor_)) return false;
  nonce_ = nonce;
  if (sequence > floor_) floor_ = sequence;
  return true;
}
void WirelessPresence::reset(uint64_t local_nonce) {
  local_nonce_ = local_nonce;
  sequence_ = pending_sequence_ = pending_since_ = last_probe_ = last_seen_ = 0;
  ready_ = probed_ = seen_ = connected_ = false;
}
void WirelessPresence::expire(uint32_t now_ms) {
  if (pending_sequence_ && static_cast<uint32_t>(now_ms - pending_since_) >= kWirelessProbeReplyMs)
    pending_sequence_ = 0;
  if (connected_ && static_cast<uint32_t>(now_ms - last_seen_) >= kWirelessPeerTimeoutMs)
    connected_ = false;
}
void WirelessPresence::setReady(bool ready, uint32_t now_ms) {
  expire(now_ms);
  ready_ = ready && local_nonce_;
  if (!ready_) {
    connected_ = false; pending_sequence_ = 0; probed_ = false;
  }
}
bool WirelessPresence::nextProbe(uint32_t now_ms, uint32_t& sequence) {
  expire(now_ms);
  if (!ready_ || exhausted() || (probed_ && static_cast<uint32_t>(now_ms - last_probe_) < kWirelessProbeIntervalMs))
    return false;
  sequence = pending_sequence_ = ++sequence_;
  pending_since_ = last_probe_ = now_ms;
  probed_ = true;
  return true;
}
bool WirelessPresence::acceptAck(uint64_t source_nonce, uint64_t target_nonce, uint32_t sequence, uint32_t now_ms) {
  expire(now_ms);
  if (!ready_ || !source_nonce || target_nonce != local_nonce_ || !pending_sequence_ || sequence != pending_sequence_)
    return false;
  pending_sequence_ = 0;
  last_seen_ = now_ms; seen_ = connected_ = true;
  return true;
}
bool WirelessPresence::connected(uint32_t now_ms) const {
  return ready_ && connected_ && static_cast<uint32_t>(now_ms - last_seen_) < kWirelessPeerTimeoutMs;
}
bool WirelessPresence::lastSeenAge(uint32_t now_ms, uint32_t& age_ms) const {
  if (!seen_) return false;
  age_ms = static_cast<uint32_t>(now_ms - last_seen_);
  return true;
}
}  // namespace ai_maker
