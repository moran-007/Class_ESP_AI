#include "wireless_types.h"
#include <cstring>

namespace ai_maker {
namespace {
bool integer(JsonVariantConst value) { return value.is<int>() && !value.is<bool>(); }
bool contains(JsonObjectConst object, const char* key) {
  for (JsonPairConst item : object) if (item.key() == key) return true;
  return false;
}
bool plainText(JsonVariantConst value, size_t maximum) {
  if (!value.is<const char*>()) return false;
  const auto text = value.as<JsonString>();
  return text.size() && text.size() <= maximum && std::strlen(text.c_str()) == text.size();
}
int hex(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}
bool unicastMac(const std::string& text) {
  if (text.size() != 17) return false;
  unsigned bytes[6]{};
  for (int i = 0; i < 6; ++i) {
    if (hex(text[i * 3]) < 0 || hex(text[i * 3 + 1]) < 0 || (i < 5 && text[i * 3 + 2] != ':')) return false;
    bytes[i] = static_cast<unsigned>(hex(text[i * 3]) * 16 + hex(text[i * 3 + 1]));
  }
  unsigned any = 0;
  for (unsigned byte : bytes) any |= byte;
  return any && !(bytes[0] & 1U);
}
bool unicastIp(const std::string& text) {
  unsigned bytes[4]{};
  size_t at = 0;
  for (size_t i = 0; i < 4; ++i) {
    const size_t start = at;
    while (at < text.size() && text[at] >= '0' && text[at] <= '9') {
      bytes[i] = bytes[i] * 10 + static_cast<unsigned>(text[at++] - '0');
      if (bytes[i] > 255 || at - start > 3) return false;
    }
    if (at == start || (at - start > 1 && text[start] == '0')) return false;
    if (i < 3 && (at == text.size() || text[at++] != '.')) return false;
  }
  // First version deliberately excludes .0/.255: no peer subnet mask is stored.
  return at == text.size() && bytes[0] > 0 && bytes[0] < 224 && bytes[0] != 127 && bytes[3] > 0 && bytes[3] < 255;
}
}

bool parseWirelessProfile(JsonObjectConst object, WirelessProfile& profile, std::string& error) {
  const auto reject = [&]() {
    error = "Expected role off/master/slave, mode off/espnow/lan, one unicast MAC/IPv4 peer, 32 hex key, channel 1..13 and port 1024..65535";
    return false;
  };
  if (object.isNull()) return reject();
  for (JsonPairConst item : object) {
    if (item.key() != "role" && item.key() != "mode" && item.key() != "peer" && item.key() != "key" && item.key() != "channel" && item.key() != "port") return reject();
    if ((item.key() == "channel" || item.key() == "port") && !integer(item.value())) return reject();
  }
  if (!plainText(object["mode"], 8)) return reject();
  WirelessProfile next;
  next.mode = object["mode"].as<std::string>();
  if (contains(object, "role")) {
    if (!plainText(object["role"], 6)) return reject();
    next.role = object["role"].as<std::string>();
    if (next.role != "off" && next.role != "master" && next.role != "slave") return reject();
    next.role_configured = true;
  }
  if (next.mode == "off" && !contains(object, "peer") && !contains(object, "key")) {
    if (contains(object, "channel") || contains(object, "port")) return reject();
    profile = next; error.clear(); return true;
  }
  if (!plainText(object["peer"], 17) || !plainText(object["key"], 32)) return reject();
  next.peer = object["peer"].as<std::string>();
  next.key = object["key"].as<std::string>();
  if (next.key.size() != 32) return reject();
  for (char& c : next.key) {
    const int digit = hex(c);
    if (digit < 0) return reject();
    c = "0123456789abcdef"[digit];
  }
  if (!object["channel"].isNull()) {
    if (!integer(object["channel"])) return reject();
    next.channel = object["channel"];
  }
  if (!object["port"].isNull()) {
    if (!integer(object["port"])) return reject();
    next.port = object["port"];
  }
  if (next.channel < 1 || next.channel > 13 || next.port < 1024 || next.port > 65535) return reject();
  if (next.mode == "espnow") {
    if (!unicastMac(next.peer)) return reject();
    for (char& c : next.peer) if (c >= 'A' && c <= 'F') c = static_cast<char>(c - 'A' + 'a');
  } else if (next.mode == "lan") {
    if (!unicastIp(next.peer)) return reject();
  } else if (next.mode == "off") {
    if (!unicastMac(next.peer) && !unicastIp(next.peer)) return reject();
  } else return reject();
  profile = next;
  error.clear();
  return true;
}

bool wirelessAllowedOperation(const std::string& op) {
  for (const auto* allowed : {"device.info", "device.status", "pins.list", "session.open", "session.heartbeat",
       "session.close", "outputs.stop", "led.set", "led.off", "gpio.setup", "gpio.read", "gpio.write", "gpio.release", "adc.read", "pwm.write",
       "pages.info", "pages.show", "pages.text", "display.begin", "display.fill", "display.text", "display.brightness", "display.rotation", "display.release"})
    if (op == allowed) return true;
  return false;
}
bool wirelessRequestsLocalIoExtension(const std::string& operation, JsonObjectConst args) {
  if (operation == "gpio.setup")
    return contains(args, "initial") || contains(args, "frequency_hz") || args["mode"] == "output_open_drain" ||
           contains(args, "timeout_ms") || contains(args, "safe_level") ||
           contains(args, "debounce_ms") || contains(args, "edge");
  if (operation == "adc.read")
    return contains(args, "samples") || contains(args, "filter") || contains(args, "attenuation_db");
  if (operation == "pwm.write")
    return contains(args, "pulse_us") || (args["duty"].is<double>() && !integer(args["duty"]));
  return false;
}
}  // namespace ai_maker
