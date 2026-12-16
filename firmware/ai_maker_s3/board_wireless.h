#pragma once
#include <cstdint>
#include <string>

namespace ai_maker {
class DeviceCore;
class BoardWireless {
 public:
  BoardWireless();
  ~BoardWireless();
  BoardWireless(const BoardWireless&) = delete;
  BoardWireless& operator=(const BoardWireless&) = delete;
  void begin(const std::string& stored);
  bool apply(const std::string& stored, std::string& error);
  void service(DeviceCore& core);
  // peer_last_seen_ms is age since a matching authenticated ProbeAck, or null
  // before any such Ack. Presence and application traffic reveal no boot/key.
  std::string status() const;
  bool exchange(const std::string& request, std::string& response, std::string& error);
  bool publishEvent(const std::string& name, const std::string& data, uint32_t& sequence, std::string& error);
  std::string readEvents(int limit);
  bool usesEspNow() const;
  bool requiresAwakeRadio() const;
 private:
  struct Impl;
  Impl* impl_ = nullptr;
  DeviceCore* core_ = nullptr;
};
}  // namespace ai_maker
