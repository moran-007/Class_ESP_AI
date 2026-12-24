#pragma once
#include <ArduinoJson.h>
#include <string>

namespace ai_maker {
struct WirelessProfile {
  std::string mode = "off", peer, key;
  std::string role = "off";
  bool role_configured = false;
  int channel = 6, port = 8765;
};

// Legacy paired records remain readable but inactive until role is explicit.
bool parseWirelessProfile(JsonObjectConst object, WirelessProfile& profile, std::string& error);
bool wirelessAllowedOperation(const std::string& operation);
bool wirelessRequestsLocalIoExtension(const std::string& operation, JsonObjectConst args);
}  // namespace ai_maker
