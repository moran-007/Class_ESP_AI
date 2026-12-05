#include "device_core.h"
#include "wireless_types.h"
#include <cstring>

namespace ai_maker {
namespace {
void reject(JsonDocument& response, const char* code, const char* message) {
  response["ok"] = false; response["code"] = code;
  response["message"] = message; response.remove("data");
}
bool validText(JsonVariantConst value, size_t maximum) {
  if (!value.is<const char*>()) return false;
  const auto string = value.as<JsonString>();
  return string.size() && string.size() <= maximum && std::strlen(string.c_str()) == string.size();
}
}

void DeviceCore::dispatchWireless(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!hardware_.wirelessAvailable())
    return reject(response, "UNSUPPORTED_CAPABILITY", "Build master or slave firmware for wireless IO");
  if (op == "wireless.status") {
    if (args.size()) return reject(response, "INVALID_ARGUMENT", "wireless.status takes no arguments");
    JsonDocument status;
    if (deserializeJson(status, hardware_.wirelessStatus()) || !status.is<JsonObject>())
      return reject(response, "HARDWARE_ERROR", "Wireless status unavailable");
    response["data"] = status;
    return;
  }
  if (op == "wireless.configure") {
    WirelessProfile profile; std::string error;
    if (!parseWirelessProfile(args, profile, error))
      return reject(response, "INVALID_ARGUMENT", "Expected mode espnow/lan, unicast peer, 32 hex key, channel1..13, port1024..65535");
    JsonDocument record;
    record["mode"] = profile.mode; record["peer"] = profile.peer; record["key"] = profile.key;
    record["channel"] = profile.channel; record["port"] = profile.port;
    std::string stored; serializeJson(record, stored);
    if (!hardware_.saveWirelessProfile(stored))
      return reject(response, "STORAGE_ERROR", "Wireless profile could not be saved; active profile unchanged");
    response["data"]["saved"] = true;
    response["data"]["reboot_required"] = true;
    return;
  }
  JsonDocument status;
  if (deserializeJson(status, hardware_.wirelessStatus()) || status["role"] != "master")
    return reject(response, "UNSUPPORTED_CAPABILITY", "Only master firmware can forward wireless IO");
  if (args.size() != 1 || !args["request"].is<JsonObjectConst>())
    return reject(response, "INVALID_ARGUMENT", "Expected one nested request object");
  const auto request = args["request"].as<JsonObjectConst>();
  if (request["kind"] != "request" || !request["protocol_version"].is<int>() ||
      request["protocol_version"].is<bool>() || request["protocol_version"] != 1 ||
      !validText(request["request_id"], 64) || !validText(request["op"], 64) ||
      !request["args"].is<JsonObjectConst>())
    return reject(response, "INVALID_ARGUMENT", "Expected a protocol v1 request with request_id, op and args");
  const auto remote_op = request["op"].as<std::string>();
  if (!wirelessAllowedOperation(remote_op))
    return reject(response, "UNSUPPORTED_OPERATION", "Wireless v1 permits identity, session and ordinary GPIO/ADC/PWM only");
  if (remote_op == "adc.read" && request["args"]["pin"].is<int>() &&
      (request["args"]["pin"].as<int>() < 1 || request["args"]["pin"].as<int>() > 10))
    return reject(response, "UNSUPPORTED_CAPABILITY", "Wireless v1 ADC is limited to ADC1 GPIO1..10");
  std::string encoded; serializeJson(request, encoded);
  if (encoded.size() > kMaxLine)
    return reject(response, "LINE_TOO_LONG", "Wireless application request exceeds 4096 bytes");
  std::string incoming, error;
  if (!hardware_.wirelessExchange(encoded, incoming, error)) {
    const char* code = error == "WIRELESS_TIMEOUT" ? "WIRELESS_TIMEOUT" :
        error == "WIRELESS_SEND_FAILED" ? "WIRELESS_SEND_FAILED" : "WIRELESS_NOT_READY";
    return reject(response, code, "Wireless request failed; remote result may be unknown; no automatic retry");
  }
  JsonDocument remote;
  if (incoming.size() > kMaxLine || deserializeJson(remote, incoming) ||
      remote["kind"] != "response" || !remote["protocol_version"].is<int>() ||
      remote["protocol_version"].is<bool>() || remote["protocol_version"] != 1 ||
      remote["request_id"] != request["request_id"] || !remote["ok"].is<bool>() ||
      !validText(remote["code"], 64) ||
      (remote["ok"].as<bool>() && (remote["code"] != "OK" || !remote["data"].is<JsonObjectConst>())) ||
      (!remote["ok"].as<bool>() && !remote["message"].is<const char*>()))
    return reject(response, "WIRELESS_PROTOCOL_ERROR", "Invalid or mismatched wireless application response");
  response["data"]["response"] = remote;
  if (measureJson(response) > kMaxLine)
    return reject(response, "RESPONSE_TOO_LARGE", "Nested wireless response exceeds USB line limit; request a smaller page");
}
}  // namespace ai_maker
