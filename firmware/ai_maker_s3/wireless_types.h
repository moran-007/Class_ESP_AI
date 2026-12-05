#pragma once
#include <ArduinoJson.h>
#include <string>

namespace ai_maker {
struct WirelessProfile {
  std::string mode = "off", peer, key;
  int channel = 6, port = 8765;
};

// Only explicit espnow/lan profiles are accepted. An absent NVS record means off.
bool parseWirelessProfile(JsonObjectConst object, WirelessProfile& profile, std::string& error);
bool wirelessAllowedOperation(const std::string& operation);
}  // namespace ai_maker
