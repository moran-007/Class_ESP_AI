#include "device_core.h"
#include "wireless_types.h"
#include "wireless_events.h"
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
bool parseIndicatorColor(JsonVariantConst value, std::array<int, 3>& color) {
  const auto object = value.as<JsonObjectConst>();
  if (object.isNull() || object.size() != 3) return false;
  const char* channels[] = {"red", "green", "blue"};
  for (size_t i = 0; i < color.size(); ++i) {
    const auto channel = object[channels[i]];
    if (!channel.is<int>() || channel.is<bool>() || channel.as<int>() < 0 || channel.as<int>() > 32) return false;
    color[i] = channel.as<int>();
  }
  return true;
}
void writeIndicatorColor(JsonObject target, const std::array<int, 3>& color) {
  target["red"] = color[0]; target["green"] = color[1]; target["blue"] = color[2];
}
bool savedProfile(const std::string& stored, JsonDocument& document, WirelessProfile& profile) {
  std::string error;
  return stored.size() <= 256 && !deserializeJson(document, stored) &&
      parseWirelessProfile(document.as<JsonObjectConst>(), profile, error);
}
bool eventBatch(JsonDocument& document, int limit) {
  if (!document.is<JsonObject>() || !document["events"].is<JsonArray>() ||
      document["events"].size() > static_cast<size_t>(limit) ||
      !document["dropped"].is<uint32_t>() || document["dropped"].is<bool>()) return false;
  for (JsonObjectConst event : document["events"].as<JsonArrayConst>()) {
    if (event.isNull() || event.size() != 4 || !validText(event["name"], 32) ||
        !event["data"].is<JsonObjectConst>() || !validText(event["source"], 64) ||
        !event["sequence"].is<uint32_t>() || event["sequence"].is<bool>() ||
        event["sequence"].as<uint32_t>() == 0) return false;
    std::string data, envelope, error; serializeJson(event["data"], data);
    if (!WirelessEvents::encode(event["name"].as<std::string>(), data, envelope, error)) return false;
  }
  return true;
}
}

bool DeviceCore::parseWirelessIndicator(JsonObjectConst args, WirelessIndicatorSpec& spec) const {
  if (args.isNull() || !validText(args["mode"], 4)) return false;
  WirelessIndicatorSpec next;
  const std::string mode = args["mode"].as<std::string>();
  if (mode == "off") {
    if (args.size() != 1) return false;
  } else if (mode == "rgb") {
    for (JsonPairConst item : args) if (item.key() != "mode" && item.key() != "brightness" &&
        item.key() != "connected_color" && item.key() != "traffic_color") return false;
    next.mode = WirelessIndicatorSpec::Mode::Rgb; next.pin = kBuiltinRgbPin;
    if (!args["brightness"].isUnbound()) {
      if (!args["brightness"].is<int>() || args["brightness"].is<bool>() ||
          args["brightness"].as<int>() < 1 || args["brightness"].as<int>() > 32) return false;
      next.brightness = args["brightness"];
    }
    next.connected_color = {{0, next.brightness, 0}};
    next.traffic_color = {{0, 0, next.brightness}};
    if ((!args["connected_color"].isUnbound() && !parseIndicatorColor(args["connected_color"], next.connected_color)) ||
        (!args["traffic_color"].isUnbound() && !parseIndicatorColor(args["traffic_color"], next.traffic_color))) return false;
  } else if (mode == "gpio") {
    if (args.size() != 2 || !args["pin"].is<int>() || args["pin"].is<bool>()) return false;
    next.mode = WirelessIndicatorSpec::Mode::Gpio; next.pin = args["pin"];
    if (!validPin(next.pin) || pinReserved(next.pin)) return false;
  } else return false;
  spec = next; return true;
}

bool DeviceCore::wirelessIndicatorPin(int pin) const {
  return wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Gpio && pin == wireless_indicator_.pin;
}

bool DeviceCore::wirelessIndicatorConflict(const WirelessIndicatorSpec& spec) const {
  if (spec.mode != WirelessIndicatorSpec::Mode::Gpio) return false;
  if (servoForPin(spec.pin) || audioPin(spec.pin) || sdPin(spec.pin) ||
      modes_[spec.pin] != PinMode::Unset || peripheralForPin(spec.pin)) return true;
  if (!display_.enabled) return false;
  for (int pin : {display_.sck, display_.mosi, display_.cs, display_.dc, display_.rst, display_.backlight})
    if (pin == spec.pin) return true;
  return false;
}

bool DeviceCore::programIndicatorConflict(const ProgramModel& model) const {
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Off) return false;
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb && !model.test_kind.empty()) return true;
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Gpio) {
    JsonDocument config;
    if (deserializeJson(config, model.config_json)) return true;
    for (JsonObjectConst servo : config["servos"].as<JsonArrayConst>())
      if (servo["pin"].as<int>() == wireless_indicator_.pin) return true;
    const auto display = config["display"].as<JsonObjectConst>();
    if (!display.isNull()) for (const char* field : {"sck", "mosi", "cs", "dc", "rst", "backlight"})
      if (display[field].as<int>() == wireless_indicator_.pin) return true;
  }
  const auto conflicts = [&](const std::vector<ProgramInstruction>& instructions) {
    for (const auto& instruction : instructions) {
      if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb &&
          (instruction.op == "led.set" || instruction.op == "led.off")) return true;
      if (wireless_indicator_.mode != WirelessIndicatorSpec::Mode::Gpio) continue;
      if (instruction.op == "test.audio" || instruction.op == "test.sd") {
        JsonDocument args;
        if (deserializeJson(args, instruction.args_json)) return true;
        for (const char* field : {"bclk", "ws", "din", "dout", "sd", "clk", "cmd", "d0", "d1", "d2", "d3", "cd"})
          if (args[field].is<int>() && args[field].as<int>() == wireless_indicator_.pin) return true;
      }
      if (instruction.op != "gpio.setup" && instruction.op != "gpio.read" && instruction.op != "gpio.write" &&
          instruction.op != "gpio.release" && instruction.op != "adc.read" && instruction.op != "pwm.write" &&
          instruction.op != "if.digital" && instruction.op != "if.analog") continue;
      JsonDocument args;
      if (deserializeJson(args, instruction.args_json) || args["pin"].as<int>() == wireless_indicator_.pin) return true;
    }
    return false;
  };
  if (conflicts(model.instructions)) return true;
  for (const auto& page : model.pages) if (conflicts(page.instructions)) return true;
  return false;
}

void DeviceCore::loadWirelessIndicator() {
  if (!hardware_.wirelessAvailable()) return;
  const std::string stored = hardware_.loadWirelessIndicator();
  if (stored.empty()) return;
  JsonDocument document; WirelessIndicatorSpec next;
  if (stored.size() > 256 || deserializeJson(document, stored) ||
      !parseWirelessIndicator(document.as<JsonObjectConst>(), next)) {
    wireless_indicator_error_ = "invalid_saved_indicator"; return;
  }
  // Preserve student wiring and programs. A conflicting indicator never makes
  // the main configuration invalid or rewrites either saved record.
  if (wirelessIndicatorConflict(next)) { wireless_indicator_error_ = "RESOURCE_CONFLICT"; return; }
  wireless_indicator_ = next;
  applyWirelessIndicator();
}

bool DeviceCore::releaseWirelessIndicator() {
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb) {
    led_driver_ok_ = hardware_.writeLed(0, 0, 0);
    if (!led_driver_ok_) { wireless_indicator_error_ = "indicator_output_failed"; return false; }
    led_ = {{0, 0, 0}};
  } else if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Gpio && wireless_indicator_pin_attached_) {
    if (!hardware_.writeDigital(wireless_indicator_.pin, 0)) {
      wireless_indicator_error_ = "indicator_output_failed"; return false;
    }
    hardware_.releasePin(wireless_indicator_.pin);
    wireless_indicator_pin_attached_ = false;
  }
  wireless_indicator_output_ = -1;
  return true;
}

bool DeviceCore::applyWirelessIndicator() {
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Off) return true;
  const int desired = maintenance_ || storage_fault_ || reset_pending_ || !wireless_indicator_connected_ ? 0 :
      wireless_indicator_traffic_ ? 2 : 1;
  if (wireless_indicator_output_ == desired && wireless_indicator_error_.empty()) return true;
  bool ok = false;
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb) {
    const std::array<int, 3> color = desired == 1 ? wireless_indicator_.connected_color :
        desired == 2 ? wireless_indicator_.traffic_color : std::array<int, 3>{{0, 0, 0}};
    led_driver_ok_ = hardware_.writeLed(color[0], color[1], color[2]);
    ok = led_driver_ok_;
    if (ok) led_ = color;
  } else {
    if (!wireless_indicator_pin_attached_) {
      if (!hardware_.configurePin(wireless_indicator_.pin, PinMode::Output)) {
        hardware_.releasePin(wireless_indicator_.pin);
        wireless_indicator_error_ = "indicator_output_failed"; return false;
      }
      wireless_indicator_pin_attached_ = true;
    }
    ok = hardware_.writeDigital(wireless_indicator_.pin, desired == 1 ? 1 : 0);
  }
  if (!ok) { wireless_indicator_output_ = -1; wireless_indicator_error_ = "indicator_output_failed"; return false; }
  wireless_indicator_error_.clear(); wireless_indicator_output_ = desired;
  return true;
}

void DeviceCore::updateWirelessIndicator(bool connected, bool traffic, uint32_t now_ms) {
  (void)now_ms;  // Presence expiry and traffic pulse timing belong to BoardWireless.
  wireless_indicator_connected_ = connected; wireless_indicator_traffic_ = traffic;
  applyWirelessIndicator();
}

void DeviceCore::writeWirelessIndicatorInfo(JsonObject target) const {
  const auto mode = wireless_indicator_.mode;
  target["mode"] = mode == WirelessIndicatorSpec::Mode::Rgb ? "rgb" : mode == WirelessIndicatorSpec::Mode::Gpio ? "gpio" : "off";
  if (mode == WirelessIndicatorSpec::Mode::Gpio) target["pin"] = wireless_indicator_.pin;
  if (mode == WirelessIndicatorSpec::Mode::Rgb) {
    target["brightness"] = wireless_indicator_.brightness;
    writeIndicatorColor(target["connected_color"].to<JsonObject>(), wireless_indicator_.connected_color);
    writeIndicatorColor(target["traffic_color"].to<JsonObject>(), wireless_indicator_.traffic_color);
  }
  target["owner"] = mode == WirelessIndicatorSpec::Mode::Off ? "" : "wireless_indicator";
  target["state"] = !wireless_indicator_error_.empty() ? "error" : mode == WirelessIndicatorSpec::Mode::Off ? "off" :
      maintenance_ || storage_fault_ || reset_pending_ ? "maintenance" : !wireless_indicator_connected_ ? "offline" :
      wireless_indicator_traffic_ ? "traffic" : "connected";
  target["error"] = wireless_indicator_error_; target["physical_verified"] = false;
}

void DeviceCore::dispatchWireless(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!hardware_.wirelessAvailable())
    return reject(response, "UNSUPPORTED_CAPABILITY", "Wireless IO is unavailable on this hardware");
  if (op == "wireless.status") {
    if (args.size()) return reject(response, "INVALID_ARGUMENT", "wireless.status takes no arguments");
    JsonDocument status;
    if (deserializeJson(status, hardware_.wirelessStatus()) || !status.is<JsonObject>())
      return reject(response, "HARDWARE_ERROR", "Wireless status unavailable");
    response["data"] = status;
    JsonDocument saved; WirelessProfile profile;
    const bool configured = savedProfile(hardware_.loadWirelessProfile(), saved, profile) && profile.role_configured;
    response["data"]["saved_role"] = configured ? profile.role : "off";
    response["data"]["saved_role_configured"] = configured;
    response["data"].remove("key");
    writeWirelessIndicatorInfo(response["data"]["indicator"].to<JsonObject>());
    return;
  }
  if (op == "wireless.events") {
    if (args.size() > 1 || (args.size() == 1 && args["limit"].isUnbound()) ||
        (!args["limit"].isUnbound() && (!args["limit"].is<int>() || args["limit"].is<bool>() ||
         args["limit"].as<int>() < 1 || args["limit"].as<int>() > 4)))
      return reject(response, "INVALID_ARGUMENT", "Expected optional integer limit1..4");
    const int limit = args["limit"].isUnbound() ? 4 : args["limit"].as<int>();
    const auto batch = hardware_.wirelessReadEvents(limit);
    JsonDocument document;
    if (batch.size() > kMaxLine || deserializeJson(document, batch, DeserializationOption::NestingLimit(24)) ||
        !eventBatch(document, limit))
      return reject(response, "HARDWARE_ERROR", "Invalid wireless event batch");
    response["data"] = document;
    response["data"]["physical_verified"] = false;
    if (measureJson(response) > kMaxLine)
      return reject(response, "RESPONSE_TOO_LARGE", "Wireless event batch exceeds USB line limit");
    return;
  }
  if (op == "wireless.emit") {
    if (args.size() != 2 || !validText(args["name"], 32) || !args["data"].is<JsonObjectConst>())
      return reject(response, "INVALID_ARGUMENT", "Expected event name and object data");
    std::string data, envelope, error;
    serializeJson(args["data"], data);
    const auto name = args["name"].as<std::string>();
    if (!WirelessEvents::encode(name, data, envelope, error))
      return reject(response, "INVALID_ARGUMENT", "Event name must match [A-Za-z][A-Za-z0-9_.-]{0,31}; object data <=384 bytes and envelope <=512 bytes");
    uint32_t sequence = 0;
    if (!hardware_.wirelessPublishEvent(name, data, sequence, error))
      return reject(response, error == "WIRELESS_SEND_FAILED" ? "WIRELESS_SEND_FAILED" : "WIRELESS_NOT_READY",
                    "Wireless event failed; delivery is unconfirmed and no automatic retry is made");
    if (!sequence)
      return reject(response, "HARDWARE_ERROR", "Wireless event returned an invalid sequence; delivery remains unconfirmed");
    response["data"]["sent"] = true; response["data"]["sequence"] = sequence;
    response["data"]["delivery"] = "unconfirmed"; response["data"]["physical_verified"] = false;
    return;
  }
  if (op == "wireless.role.set" || op == "wireless.apply") {
    if (!maintenance_)
      return reject(response, "MAINTENANCE_REQUIRED", "Enter maintenance before applying wireless role or profile");
    const bool changing = op == "wireless.role.set";
    if ((changing && (args.size() != 1 || !validText(args["role"], 6) ||
        (args["role"] != "master" && args["role"] != "slave" && args["role"] != "off"))) || (!changing && args.size()))
      return reject(response, "INVALID_ARGUMENT", "role.set requires role off/master/slave; apply takes no arguments");
    std::string stored = hardware_.loadWirelessProfile();
    JsonDocument document; WirelessProfile profile;
    if (stored.empty() && changing) document["mode"] = "off";
    else if (!savedProfile(stored, document, profile))
      return reject(response, "INVALID_ARGUMENT", "Saved wireless profile is unavailable or invalid; configure it before applying");
    if (changing) {
      document["role"] = args["role"];
      std::string error;
      if (!parseWirelessProfile(document.as<JsonObjectConst>(), profile, error))
        return reject(response, "INVALID_ARGUMENT", "Saved wireless profile is invalid; configure it before changing role");
      stored.clear(); serializeJson(document, stored);
      if (!hardware_.saveWirelessProfile(stored))
        return reject(response, "STORAGE_ERROR", "Wireless role was not saved; active profile unchanged");
    } else if (!profile.role_configured)
      return reject(response, "WIRELESS_NOT_READY", "Set an explicit wireless role before applying a legacy profile");
    const bool wifi_available = hardware_.wifiAvailable();
    std::string error;
    const bool applied = hardware_.applyWirelessProfile(stored, error);
    const bool station_available = hardware_.wifiAvailable();
    if (wifi_available != station_available) {
      wifi_saved_ = {}; wifi_candidate_ = {}; wifi_ip_.clear();
      wifi_connecting_ = wifi_retry_ = false;
      wifi_state_ = "unconfigured"; wifi_provisioning_ = "idle"; wifi_error_ = "";
      if (station_available) {
        loadWifi();
        loadClock();
      }
    }
    if (!applied) {
      reject(response, "HARDWARE_ERROR", changing ? "Wireless role saved; applying failed, check wireless.status and retry wireless.apply" :
             "Applying saved wireless profile failed; check wireless.status");
      response["data"]["saved"] = true; response["data"]["applied"] = false;
      response["data"]["reboot_required"] = false; response["data"]["role"] = profile.role;
      return;
    }
    if (changing) response["data"]["saved"] = true;
    response["data"]["applied"] = true; response["data"]["reboot_required"] = false;
    response["data"]["role"] = profile.role;
    return;
  }
  if (op == "wireless.indicator.configure") {
    if (!maintenance_) return reject(response, "MAINTENANCE_REQUIRED", "Enter maintenance before changing the indicator output");
    WirelessIndicatorSpec next;
    if (!parseWirelessIndicator(args, next))
      return reject(response, "INVALID_ARGUMENT", "Expected mode off; rgb with optional brightness1..32 and connected_color/traffic_color RGB objects0..32; or gpio with one usable high-active pin");
    if (wirelessIndicatorConflict(next))
      return reject(response, "RESOURCE_CONFLICT", "Indicator GPIO is assigned to an existing device or session output");
    JsonDocument document;
    document["mode"] = next.mode == WirelessIndicatorSpec::Mode::Rgb ? "rgb" : next.mode == WirelessIndicatorSpec::Mode::Gpio ? "gpio" : "off";
    if (next.mode == WirelessIndicatorSpec::Mode::Rgb) {
      document["brightness"] = next.brightness;
      writeIndicatorColor(document["connected_color"].to<JsonObject>(), next.connected_color);
      writeIndicatorColor(document["traffic_color"].to<JsonObject>(), next.traffic_color);
    }
    if (next.mode == WirelessIndicatorSpec::Mode::Gpio) document["pin"] = next.pin;
    std::string stored; serializeJson(document, stored);
    if (!hardware_.saveWirelessIndicator(stored))
      return reject(response, "STORAGE_ERROR", "Indicator setting was not saved; current output is unchanged");
    if (!releaseWirelessIndicator())
      return reject(response, "HARDWARE_ERROR", "Setting saved for next boot; old indicator could not be released and keeps ownership");
    wireless_indicator_ = next; wireless_indicator_error_.clear();
    if (!applyWirelessIndicator())
      return reject(response, "HARDWARE_ERROR", "Indicator setting saved; output failed, check wireless.status");
    response["data"]["saved"] = true; response["data"]["reboot_required"] = false;
    writeWirelessIndicatorInfo(response["data"]["indicator"].to<JsonObject>());
    return;
  }
  if (op == "wireless.configure") {
    WirelessProfile profile; std::string error; JsonDocument record;
    record.set(args);
    if (args["role"].isUnbound()) {
      JsonDocument saved; WirelessProfile previous;
      if (!savedProfile(hardware_.loadWirelessProfile(), saved, previous) || !previous.role_configured)
        return reject(response, "INVALID_ARGUMENT", "Wireless role is required until explicitly saved; choose off, master or slave");
      record["role"] = previous.role;
    }
    if (!parseWirelessProfile(record.as<JsonObjectConst>(), profile, error))
      return reject(response, "INVALID_ARGUMENT", "Expected role off/master/slave, mode espnow/lan, unicast peer, 32 hex key, channel1..13, port1024..65535; mode off permits an unpaired role");
    record["role"] = profile.role; record["mode"] = profile.mode;
    if (profile.mode != "off") {
      record["peer"] = profile.peer; record["key"] = profile.key;
      record["channel"] = profile.channel; record["port"] = profile.port;
    }
    std::string stored; serializeJson(record, stored);
    if (!hardware_.saveWirelessProfile(stored))
      return reject(response, "STORAGE_ERROR", "Wireless profile could not be saved; active profile unchanged");
    response["data"]["saved"] = true;
    response["data"]["reboot_required"] = true;
    return;
  }
  JsonDocument status;
  if (deserializeJson(status, hardware_.wirelessStatus()) ||
      (status["role"] != "master" && status["role"] != "slave"))
    return reject(response, "WIRELESS_NOT_READY", "Set and apply a master or slave role before wireless requests");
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
    return reject(response, "UNSUPPORTED_OPERATION", "Wireless permits identity, session, LED, GPIO/ADC/PWM and runtime screen/page commands only");
  if (wirelessRequestsLocalIoExtension(remote_op, request["args"].as<JsonObjectConst>()))
    return reject(response, "UNSUPPORTED_CAPABILITY", "Extended GPIO, ADC and PWM parameters require local USB");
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
