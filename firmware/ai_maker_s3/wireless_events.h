#pragma once
#include "wireless_frame.h"
#include <deque>
#include <string>

namespace ai_maker {
constexpr size_t kWirelessEventDataBytes = 384;
constexpr size_t kWirelessEventBytes = 512;
constexpr size_t kWirelessEventQueueSize = 8;

// Application events have their own receive stream and replay history. Neither
// greetings nor RPC requests/responses may mutate this state.
class WirelessEvents {
 public:
  static bool encode(const std::string& name, const std::string& data,
                     std::string& envelope, std::string& error);
  bool accept(const WirelessFrame& frame, uint64_t local_nonce, uint32_t now_ms, std::string& error);
  std::string read(const std::string& source, int limit);
  size_t pending() const { return queue_.size(); }
  uint32_t dropped() const { return dropped_; }
 private:
  struct Event { std::string name, data; uint32_t sequence = 0; };
  uint64_t peer_nonce_ = 0;
  uint32_t dropped_ = 0;
  WirelessReassembler assembler_;
  WirelessReplayWindow replay_;
  std::deque<Event> queue_;
};
}  // namespace ai_maker
