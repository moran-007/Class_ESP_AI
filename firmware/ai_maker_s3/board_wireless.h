#pragma once
#include <string>

#ifndef AI_MAKER_WIRELESS_ROLE
#define AI_MAKER_WIRELESS_ROLE 0
#endif
static_assert(AI_MAKER_WIRELESS_ROLE >= 0 && AI_MAKER_WIRELESS_ROLE <= 2, "Wireless role must be disabled/master/slave");

namespace ai_maker {
class DeviceCore;
class BoardWireless {
 public:
  BoardWireless();
  ~BoardWireless();
  BoardWireless(const BoardWireless&) = delete;
  BoardWireless& operator=(const BoardWireless&) = delete;
  void begin(const std::string& stored);
  void service(DeviceCore& core);
  // peer_last_seen_ms is age since a matching authenticated ProbeAck, or null
  // before any such Ack. Presence and application traffic reveal no boot/key.
  std::string status() const;
  bool exchange(const std::string& request, std::string& response, std::string& error);
  bool usesEspNow() const;
 private:
  struct Impl;
  Impl* impl_ = nullptr;
};
}  // namespace ai_maker
