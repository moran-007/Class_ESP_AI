#include "device_core.h"
#include "fake_hardware.h"
#include "wireless_types.h"
#include <deque>
#include <iostream>
#include <stdexcept>

namespace {
void check(bool condition, const char* message) {
  if (!condition) throw std::runtime_error(message);
}
JsonDocument call(ai_maker::DeviceCore& core, const char* op, const std::string& args = "{}",
                  const char* session = "usb", uint32_t now = 0) {
  JsonDocument request, response, arguments;
  check(!deserializeJson(arguments, args), "fixture arguments parse");
  request["kind"] = "request"; request["protocol_version"] = 1;
  request["request_id"] = "distributed-test"; request["op"] = op;
  request["session_id"] = session; request["args"] = arguments;
  std::string encoded; serializeJson(request, encoded);
  const auto output = core.process(encoded, now);
  check(output.size() <= ai_maker::kMaxLine, "USB response fits 4096 bytes");
  check(!deserializeJson(response, output), "response parses");
  return response;
}
std::string encode(const JsonDocument& document) {
  std::string result; serializeJson(document, result); return result;
}
const std::string pairing = R"({"mode":"espnow","peer":"02:00:00:00:00:02","key":"0123456789abcdef0123456789abcdef","channel":6,"port":8765})";

class DistributedHardware : public FakeHardware {
 public:
  std::string stored, role = "off", apply_error, event_error;
  std::string indicator = R"({"mode":"off"})";
  bool save_wireless_ok = true, role_configured = false;
  int applies = 0, wireless_saves = 0, exchanges = 0, emitted = 0, reads = 0;
  uint32_t sequence = 0, dropped = 0;
  ai_maker::DeviceCore* peer = nullptr;
  DistributedHardware* peer_hardware = nullptr;
  std::deque<std::string> events;
  bool wirelessAvailable() const override { return true; }
  std::string wirelessStatus() const override {
    JsonDocument status;
    status["role"] = role; status["mode"] = "espnow";
    status["role_configured"] = role_configured;
    status["ready"] = role != "off"; status["physical_verified"] = false;
    return encode(status);
  }
  std::string loadWirelessProfile() override { return stored; }
  bool saveWirelessProfile(const std::string& value) override {
    ++wireless_saves;
    if (!save_wireless_ok) return false;
    stored = value; return true;
  }
  bool applyWirelessProfile(const std::string& value, std::string& error) override {
    ++applies;
    if (!apply_error.empty()) { error = apply_error; return false; }
    JsonDocument record; deserializeJson(record, value);
    role = record["role"] | "off"; role_configured = !record["role"].isUnbound(); return true;
  }
  std::string loadWirelessIndicator() override { return indicator; }
  bool wirelessExchange(const std::string& request, std::string& response, std::string& error) override {
    ++exchanges;
    if (role == "off" || !peer) { error = "WIRELESS_NOT_READY"; return false; }
    response = peer->process(request, 0); return true;
  }
  bool wirelessPublishEvent(const std::string& name, const std::string& data,
                            uint32_t& next, std::string& error) override {
    ++emitted;
    if (!event_error.empty()) { error = event_error; return false; }
    if (role == "off" || !peer_hardware) { error = "WIRELESS_NOT_READY"; return false; }
    JsonDocument event, payload; deserializeJson(payload, data);
    event["name"] = name; event["data"] = payload;
    event["source"] = "02:00:00:00:00:01"; event["sequence"] = ++sequence;
    next = sequence;
    if (peer_hardware->events.size() == 8) { peer_hardware->events.pop_front(); ++peer_hardware->dropped; }
    peer_hardware->events.push_back(encode(event)); return true;
  }
  std::string wirelessReadEvents(int limit) override {
    ++reads;
    JsonDocument batch; auto result = batch["events"].to<JsonArray>();
    while (limit-- > 0 && !events.empty()) {
      JsonDocument event; deserializeJson(event, events.front()); events.pop_front(); result.add(event);
    }
    batch["dropped"] = dropped; batch["physical_verified"] = false;
    return encode(batch);
  }
};
class WifiSwitchHardware : public DistributedHardware {
 public:
  bool wifi_available = false;
  int wifi_loads = 0, wifi_starts = 0, clock_loads = 0;
  ai_maker::ClockSpec applied_clock;
  bool wifiAvailable() const override { return wifi_available; }
  bool loadWifi(std::string& value) override {
    ++wifi_loads; value = R"({"ssid":"classroom","password":"classroom-secret"})"; return true;
  }
  bool startWifi(const std::string& ssid, const std::string& password) override {
    ++wifi_starts; return ssid == "classroom" && password == "classroom-secret";
  }
  bool clockAvailable() const override { return wifi_available; }
  bool loadClock(std::string& value) override {
    ++clock_loads;
    value = R"({"schema_version":1,"enabled":true,"timezone_minutes":480,"server":"time.example"})";
    return true;
  }
  bool applyClock(const ai_maker::ClockSpec& spec) override {
    applied_clock = spec;
    return true;
  }
  bool applyWirelessProfile(const std::string& value, std::string& error) override {
    if (!DistributedHardware::applyWirelessProfile(value, error)) return false;
    wifi_available = role == "off"; return true;
  }
};
class InvalidEventHardware : public DistributedHardware {
 public:
  bool wirelessPublishEvent(const std::string&, const std::string&, uint32_t& next, std::string&) override {
    next = 0; return true;
  }
  std::string wirelessReadEvents(int) override {
    return R"({"events":[{"name":"invalid","data":{},"source":"peer","sequence":0}],"dropped":0,"physical_verified":false})";
  }
};
JsonDocument bridge(ai_maker::DeviceCore& core, const char* op, const char* args = "{}",
                    const char* remote_session = "radio", const char* local_session = "usb") {
  JsonDocument wrapper, request, arguments; deserializeJson(arguments, args);
  request["kind"] = "request"; request["protocol_version"] = 1;
  request["request_id"] = "bridge"; request["session_id"] = remote_session;
  request["op"] = op; request["args"] = arguments; wrapper["request"] = request;
  return call(core, "wireless.request", encode(wrapper), local_session);
}
void roleTests() {
  DistributedHardware hw; hw.stored = pairing;
  ai_maker::DeviceCore core(hw); core.begin();
  const auto identity = call(core, "device.info");
  const auto capabilities = identity["data"]["capabilities"];
  for (const auto* name : {"wireless_unified", "wireless_runtime_role", "wireless_bidirectional", "wireless_events"})
    check(capabilities[name] == true, "unified capabilities available while role off");
  auto status = call(core, "wireless.status", "{}", "");
  check(status["data"]["role"] == "off" && status["data"]["saved_role"] == "off" &&
        status["data"]["role_configured"] == false && status["data"]["saved_role_configured"] == false,
        "legacy NVS stays inactive until explicit role");
  check(encode(status).find("0123456789abcdef") == std::string::npos, "status never returns pairing key");
  check(call(core, "wireless.role.set", R"({"role":"master"})")["code"] == "SESSION_REQUIRED", "role requires session");
  check(call(core, "wireless.apply")["code"] == "SESSION_REQUIRED", "apply requires session");
  call(core, "session.open");
  check(call(core, "wireless.configure", pairing)["code"] == "INVALID_ARGUMENT", "legacy configure requires explicit role");
  check(call(core, "wireless.role.set", R"({"role":"master"})")["code"] == "MAINTENANCE_REQUIRED", "role requires maintenance");
  check(call(core, "wireless.apply")["code"] == "MAINTENANCE_REQUIRED", "apply requires maintenance");
  call(core, "maintenance.enter");
  check(call(core, "wireless.apply")["code"] == "WIRELESS_NOT_READY", "legacy profile cannot activate without explicit role");
  const auto saved_state = hw.state; const auto saved_pages = hw.page_slots;
  hw.program_state = "student-program"; const auto saved_program = hw.program_state;
  check(call(core, "wireless.role.set", R"({"role":"Master"})")["code"] == "INVALID_ARGUMENT", "role is exact enum");
  check(call(core, "wireless.role.set", R"({"role":"master","unexpected":1})")["code"] == "INVALID_ARGUMENT", "role rejects extra arguments");
  auto changed = call(core, "wireless.role.set", R"({"role":"master"})");
  check(changed["ok"] == true && changed["data"]["saved"] == true && changed["data"]["applied"] == true &&
        changed["data"]["reboot_required"] == false && changed["data"]["role"] == "master" && hw.role == "master", "role patch applies without MCU reboot");
  JsonDocument record; deserializeJson(record, hw.stored);
  check(record["peer"] == "02:00:00:00:00:02" && record["key"] == "0123456789abcdef0123456789abcdef", "role patch preserves pairing");
  check(call(core, "wireless.configure", pairing)["data"]["saved"] == true, "old configure retains explicit stored role");
  deserializeJson(record, hw.stored); check(record["role"] == "master", "old configure keeps saved role");
  const auto before = hw.stored; const auto applies = hw.applies;
  hw.save_wireless_ok = false;
  check(call(core, "wireless.role.set", R"({"role":"slave"})")["code"] == "STORAGE_ERROR" &&
        hw.applies == applies && hw.stored == before && hw.role == "master", "failed save leaves active role unchanged");
  hw.save_wireless_ok = true; hw.apply_error = "WIRELESS_SEND_FAILED";
  auto partial = call(core, "wireless.role.set", R"({"role":"slave"})");
  check(partial["ok"] == false && partial["data"]["saved"] == true && partial["data"]["applied"] == false &&
        hw.role == "master", "failed apply reports saved partial result");
  status = call(core, "wireless.status", "{}", "");
  check(status["data"]["saved_role"] == "slave" && status["data"]["role"] == "master" &&
        status["data"]["role_configured"] == true && status["data"]["saved_role_configured"] == true,
        "status distinguishes active and saved role");
  hw.apply_error.clear();
  check(call(core, "wireless.apply", R"({"extra":1})")["code"] == "INVALID_ARGUMENT", "apply takes no arguments");
  check(call(core, "wireless.apply")["data"]["role"] == "slave" && hw.role == "slave", "apply activates saved role");
  check(call(core, "wireless.role.set", R"({"role":"off"})")["data"]["applied"] == true && hw.role == "off", "off role is hot applied");
  JsonDocument explicit_profile; deserializeJson(explicit_profile, pairing); explicit_profile["role"] = "slave";
  const auto before_configure_apply = hw.applies;
  check(call(core, "wireless.configure", encode(explicit_profile))["data"]["reboot_required"] == true &&
        hw.applies == before_configure_apply && hw.role == "off", "explicit configure saves role without applying");
  check(hw.state == saved_state && hw.page_slots == saved_pages && hw.program_state == saved_program &&
        hw.indicator == R"({"mode":"off"})", "role operations preserve student state and indicator setting");
  DistributedHardware blank; ai_maker::DeviceCore empty(blank); empty.begin();
  call(empty, "session.open"); call(empty, "maintenance.enter");
  check(call(empty, "wireless.role.set", R"({"role":"master"})")["data"]["applied"] == true,
        "blank profile supports explicit unpaired role");
  deserializeJson(record, blank.stored); check(record["mode"] == "off" && record["role"] == "master", "blank profile is minimal mode off");
  DistributedHardware saving; ai_maker::DeviceCore unapplied(saving); unapplied.begin(); call(unapplied, "session.open");
  check(call(unapplied, "wireless.configure", encode(explicit_profile))["data"]["saved"] == true, "first configure accepts explicit role");
  status = call(unapplied, "wireless.status", "{}", "");
  check(status["data"]["role"] == "off" && status["data"]["role_configured"] == false &&
        status["data"]["saved_role"] == "slave" && status["data"]["saved_role_configured"] == true,
        "first configure distinguishes saved role from unapplied runtime role");
  for (const auto* op : {"wireless.role.set", "wireless.apply", "wireless.emit", "wireless.events"})
    check(!ai_maker::wirelessAllowedOperation(op), "local wireless controls never enter remote allowlist");
  WifiSwitchHardware wifi; wifi.stored = pairing; wifi.role = "master";
  ai_maker::DeviceCore reconnect(wifi); reconnect.begin();
  check(wifi.wifi_loads == 0 && wifi.clock_loads == 0, "ESP-NOW startup skips station credentials and NTP");
  call(reconnect, "session.open"); call(reconnect, "maintenance.enter");
  check(call(reconnect, "wireless.role.set", R"({"role":"off"})")["data"]["applied"] == true &&
        wifi.wifi_loads == 1, "leaving ESP-NOW reloads saved station credentials");
  check(wifi.clock_loads == 1 && wifi.applied_clock.enabled && wifi.applied_clock.server == "time.example" &&
        wifi.applied_clock.timezone_minutes == 480, "leaving ESP-NOW restores the saved clock configuration");
  reconnect.tick(1);
  check(wifi.wifi_starts == 1, "station reconnect starts on next tick without MCU restart");
}
void bridgeTests() {
  DistributedHardware a, b; a.role = "master"; b.role = "slave";
  ai_maker::DeviceCore first(a), second(b); first.begin(); second.begin();
  a.peer = &second; b.peer = &first;
  for (auto* sender : {&first, &second}) {
    auto& target = sender == &first ? second : first;
    auto& target_hw = sender == &first ? b : a;
    check(bridge(*sender, "device.info")["code"] == "SESSION_REQUIRED", "both directions need sender lease");
    call(*sender, "session.open");
    check(bridge(*sender, "device.info")["data"]["response"]["ok"] == true, "both roles may read identity");
    call(target, "session.open", "{}", "other-usb");
    check(bridge(*sender, "session.open")["data"]["response"]["code"] == "DEVICE_BUSY", "radio cannot replace target USB owner");
    call(target, "session.close", "{}", "other-usb");
    check(bridge(*sender, "session.open")["data"]["response"]["ok"] == true, "both directions open target session");
    check(call(target, "session.open", "{}", "other-usb")["code"] == "DEVICE_BUSY", "USB cannot replace target radio owner");
    check(bridge(*sender, "gpio.setup", R"({"pin":12,"mode":"output"})")["data"]["response"]["ok"] == true, "both directions configure target GPIO");
    check(bridge(*sender, "gpio.write", R"({"pin":12,"value":1})")["data"]["response"]["ok"] == true && target_hw.digital[12] == 1, "both directions write real target core");
    check(bridge(*sender, "gpio.read", R"({"pin":12})")["data"]["response"]["data"]["value"] == 1, "both directions read real target core");
    check(bridge(*sender, "adc.read", R"({"pin":11})")["code"] == "UNSUPPORTED_CAPABILITY", "both directions retain ADC1 boundary");
    check(bridge(*sender, "wireless.apply")["code"] == "UNSUPPORTED_OPERATION", "role management cannot tunnel");
    bridge(*sender, "session.close"); call(*sender, "session.close");
  }
  a.role = "off"; call(first, "session.open"); const auto sends = a.exchanges;
  check(bridge(first, "device.info")["code"] == "WIRELESS_NOT_READY" && a.exchanges == sends, "off rejects before transport");
}
void eventTests() {
  DistributedHardware a, b; a.role = "master"; b.role = "slave"; a.peer_hardware = &b; b.peer_hardware = &a;
  ai_maker::DeviceCore first(a), second(b); first.begin(); second.begin();
  check(call(first, "wireless.events", "{}", "")["data"]["events"].size() == 0, "events is sessionless empty batch");
  check(call(first, "wireless.emit", R"({"name":"button","data":{}})")["code"] == "SESSION_REQUIRED", "emit requires local lease");
  call(first, "session.open"); call(second, "session.open");
  for (const auto* name : {"", "0bad", "bad name", "a/b", "abcdefghijklmnopqrstuvwxyz1234567"}) {
    JsonDocument args; args["name"] = name; args["data"].to<JsonObject>();
    check(call(first, "wireless.emit", encode(args))["code"] == "INVALID_ARGUMENT", "invalid event name rejected");
  }
  for (const auto* args : {R"({"name":"x","data":[]})", R"({"name":"x","data":null})", R"({"name":"x","data":{},"extra":1})"})
    check(call(first, "wireless.emit", args)["code"] == "INVALID_ARGUMENT", "event exact shape and object payload required");
  JsonDocument args; args["name"] = "Button.ready-1"; args["data"]["text"] = std::string(374, 'x');
  check(measureJson(args["data"]) == 385 && call(first, "wireless.emit", encode(args))["code"] == "INVALID_ARGUMENT", "event payload bound checked before send");
  args["data"]["text"] = std::string(373, 'x');
  auto sent = call(first, "wireless.emit", encode(args));
  check(sent["data"]["sent"] == true && sent["data"]["sequence"] == 1 &&
        sent["data"]["delivery"] == "unconfirmed" && sent["data"]["physical_verified"] == false, "event send is unconfirmed and never physical verification");
  const auto reads = b.reads;
  for (const auto* invalid : {R"({"limit":0})", R"({"limit":5})", R"({"limit":true})", R"({"limit":1.5})", R"({"extra":1})"})
    check(call(second, "wireless.events", invalid, "")["code"] == "INVALID_ARGUMENT", "batch limit is integer 1..4");
  check(b.reads == reads, "invalid event read never consumes queue");
  auto received = call(second, "wireless.events", R"({"limit":1})", "");
  check(received["data"]["events"].size() == 1 && received["data"]["events"][0]["name"] == "Button.ready-1" &&
        received["data"]["events"][0]["data"]["text"].as<std::string>().size() == 373 &&
        received["data"]["events"][0]["sequence"] == 1 && received["data"]["physical_verified"] == false, "event batch preserves object payload, source and sequence");
  check(call(second, "wireless.events", "{}", "")["data"]["events"].size() == 0, "event read consumes batch");
  check(call(second, "wireless.emit", R"({"name":"reply","data":{"value":7}})")["data"]["sent"] == true &&
        call(first, "wireless.events", "{}", "")["data"]["events"][0]["data"]["value"] == 7, "slave can send structured event to master");
  for (int i = 0; i < 10; ++i) call(first, "wireless.emit", R"({"name":"burst","data":{}})");
  received = call(second, "wireless.events", "{}", "");
  check(received["data"]["events"].size() == 4 && received["data"]["dropped"] == 2, "event reads use bounded four-event batch and report drops");
  check(call(second, "wireless.events", "{}", "")["data"]["events"].size() == 4, "remaining queue is consumed next batch");
  a.event_error = "WIRELESS_SEND_FAILED"; const auto emitted = a.emitted;
  check(call(first, "wireless.emit", R"({"name":"x","data":{}})")["code"] == "WIRELESS_SEND_FAILED" && a.emitted == emitted + 1, "event failure never retries");
  a.event_error = "WIRELESS_NOT_READY";
  check(call(first, "wireless.emit", R"({"name":"x","data":{}})")["code"] == "WIRELESS_NOT_READY", "event readiness failure visible");
  InvalidEventHardware invalid; ai_maker::DeviceCore fault(invalid); fault.begin(); call(fault, "session.open");
  check(call(fault, "wireless.emit", R"({"name":"x","data":{}})")["code"] == "HARDWARE_ERROR", "zero sequence cannot become successful event reply");
  check(call(fault, "wireless.events", "{}", "")["code"] == "HARDWARE_ERROR", "zero sequence cannot enter event batch");
}
}  // namespace
int main() {
  roleTests(); bridgeTests(); eventTests();
  std::cout << "Distributed core: role migration, hot apply, dual-direction ownership and event bounds passed\n";
}
