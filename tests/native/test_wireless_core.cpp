#include "device_core.h"
#include "fake_hardware.h"
#include <iostream>
#include <stdexcept>
#include <cstdio>

namespace {
void check(bool value, const char* message) {
  if (!value) throw std::runtime_error(message);
}
JsonDocument call(ai_maker::DeviceCore& device, const char* op,
                  const char* args = "{}", const char* session = "master", uint32_t now = 0) {
  JsonDocument request, response, arguments;
  deserializeJson(arguments, args);
  request["kind"] = "request"; request["protocol_version"] = 1;
  request["request_id"] = "local-test"; request["session_id"] = session;
  request["op"] = op; request["args"] = arguments;
  std::string encoded; serializeJson(request, encoded);
  check(!deserializeJson(response, device.process(encoded, now)), "valid local response");
  return response;
}
class WirelessHardware : public FakeHardware {
 public:
  ai_maker::DeviceCore* remote = nullptr;
  bool enabled = true, writable = true, connected = true, malformed = false, oversized = false;
  std::string role = "master", stored;
  int sends = 0, saves = 0;
  uint32_t now = 0;
  bool wirelessAvailable() const override { return enabled; }
  std::string wirelessStatus() const override {
    return std::string("{\"role\":\"") + role + "\",\"mode\":\"lan\",\"configured\":true,\"ready\":true,\"physical_verified\":false}";
  }
  bool saveWirelessProfile(const std::string& profile) override {
    ++saves;
    if (!writable) return false;
    stored = profile; return true;
  }
  std::string loadWirelessProfile() override { return stored; }
  bool wirelessExchange(const std::string& request, std::string& response, std::string& error) override {
    ++sends;
    if (!connected) { error = "WIRELESS_TIMEOUT"; return false; }
    if (malformed) { response = "{}"; return true; }
    if (oversized) {
      JsonDocument input, output;
      deserializeJson(input, request);
      output["kind"] = "response"; output["protocol_version"] = 1;
      output["request_id"] = input["request_id"]; output["ok"] = true; output["code"] = "OK";
      output["data"]["padding"] = std::string(3900, 'x');
      serializeJson(output, response); return true;
    }
    response = remote->process(request, now); return true;
  }
};
class ScreenHardware : public FakeHardware {
 public:
  std::vector<std::string> text_commands;
  bool textDisplay(int x, int y, const std::string& text, uint16_t color) override {
    text_commands.push_back(text);
    return FakeHardware::textDisplay(x, y, text, color);
  }
};
JsonDocument remoteCall(ai_maker::DeviceCore& master, const char* op, const char* args = "{}",
                        const char* session = "remote", uint32_t now = 0) {
  JsonDocument wrapper, request, arguments;
  deserializeJson(arguments, args);
  request["kind"] = "request"; request["protocol_version"] = 1;
  request["request_id"] = "remote-test"; request["session_id"] = session;
  request["op"] = op; request["args"] = arguments;
  wrapper["request"] = request;
  std::string encoded; serializeJson(wrapper, encoded);
  return call(master, "wireless.request", encoded.c_str(), "master", now);
}
}

int main() {
  FakeHardware legacy_hw;
  ai_maker::DeviceCore legacy(legacy_hw); legacy.begin();
  check(call(legacy, "device.info")["data"]["capabilities"]["wireless_bridge"] == false,
        "standalone must advertise no wireless capability");
  const auto legacy_info = call(legacy, "device.info");
  for (const auto* capability : {"wireless_unified", "wireless_runtime_role", "wireless_bidirectional", "wireless_events"})
    check(legacy_info["data"]["capabilities"][capability] == false, "wireless capabilities depend on hardware availability");
  check(call(legacy, "wireless.status", "{}", "")["code"] == "UNSUPPORTED_CAPABILITY",
        "legacy status must explicitly reject unavailable wireless");
  ScreenHardware remote_hw;
  ai_maker::DeviceCore remote(remote_hw); remote.begin();
  call(remote, "session.open", "{}", "setup");
  call(remote, "maintenance.enter", "{}", "setup");
  check(call(remote, "config.apply", R"({"expected_revision":0,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}}})", "setup")["ok"] == true,
        "prepare saved display without remote reconfiguration");
  const std::string project = R"({"schema_version":1,"width":160,"height":128,"pages":[{"id":"home","background":0,"widgets":[{"id":"message","type":"text","x":4,"y":4,"text":"original","color":65535}]},{"id":"status","background":31,"widgets":[]}],"images":[]})";
  char crc[9]; std::snprintf(crc, sizeof(crc), "%08lx", static_cast<unsigned long>(ai_maker::pageCrc32(project)));
  JsonDocument upload;
  upload["bytes"] = project.size(); upload["crc32"] = crc;
  std::string upload_args; serializeJson(upload, upload_args);
  const auto opened = call(remote, "pages.upload.begin", upload_args.c_str(), "setup");
  upload.clear(); upload["upload_id"] = opened["data"]["upload_id"];
  upload["offset"] = 0; upload["data"] = ai_maker::encodePageBase64(project);
  upload_args.clear(); serializeJson(upload, upload_args);
  check(call(remote, "pages.upload.chunk", upload_args.c_str(), "setup")["ok"] == true, "prepare saved pages");
  upload.remove("offset"); upload.remove("data"); upload_args.clear(); serializeJson(upload, upload_args);
  check(call(remote, "pages.upload.commit", upload_args.c_str(), "setup")["ok"] == true, "commit fixture pages locally");
  call(remote, "maintenance.exit", "{}", "setup"); call(remote, "session.close", "{}", "setup");
  WirelessHardware master_hw; master_hw.remote = &remote;
  master_hw.stored = R"({"role":"master","mode":"off"})";
  ai_maker::DeviceCore master(master_hw); master.begin();
  check(call(master, "device.info")["data"]["capabilities"]["wireless_bridge"] == true,
        "master capability");
  check(call(master, "wireless.status", "{}", "")["data"]["role"] == "master", "sessionless status");
  check(call(master, "wireless.status", "{\"unexpected\":1}", "")["code"] == "INVALID_ARGUMENT",
        "status rejects arguments");
  check(remoteCall(master, "device.info")["code"] == "SESSION_REQUIRED" && master_hw.sends == 0,
        "master USB lease required even for remote reads");
  call(master, "session.open");
  const char* profile = R"({"mode":"espnow","peer":"02:00:00:00:00:02","key":"0123456789abcdef0123456789abcdef","channel":6,"port":8765})";
  auto configured = call(master, "wireless.configure", profile);
  check(configured["data"]["saved"] == true && configured["data"]["reboot_required"] == true,
        "pairing saved without restarting a running session");
  std::string configured_text; serializeJson(configured, configured_text);
  check(configured_text.find("0123456789abcdef") == std::string::npos && master_hw.saves == 1,
        "pairing key does not leak in reply");
  check(call(master, "wireless.configure", R"({"mode":"espnow","peer":"ff:ff:ff:ff:ff:ff","key":"bad","channel":6,"port":8765})")["code"] == "INVALID_ARGUMENT",
        "bad pairing rejected before write");
  master_hw.writable = false;
  check(call(master, "wireless.configure", profile)["code"] == "STORAGE_ERROR", "storage failure visible");
  master_hw.writable = true;
  check(remoteCall(master, "device.restore_defaults")["code"] == "UNSUPPORTED_OPERATION" && master_hw.sends == 0,
        "destructive remote operation not forwarded");
  check(remoteCall(master, "wireless.request")["code"] == "UNSUPPORTED_OPERATION", "no recursive forwarding");
  check(remoteCall(master, "gpio.setup", R"({"pin":12,"mode":"pwm","frequency_hz":25000})")["code"] ==
        "UNSUPPORTED_CAPABILITY", "wireless gateway preserves the default PWM setup contract");
  check(remoteCall(master, "pwm.write", R"({"pin":12,"duty":30.5})")["code"] ==
        "UNSUPPORTED_CAPABILITY", "wireless gateway rejects fractional duty before forwarding");
  check(remoteCall(master, "gpio.setup", R"({"pin":12,"mode":"pwm","timeout_ms":50})")["code"] ==
        "UNSUPPORTED_CAPABILITY", "wireless gateway rejects local output guard parameters");
  check(remoteCall(master, "gpio.setup", R"({"pin":12,"mode":"input","edge":"both"})")["code"] ==
        "UNSUPPORTED_CAPABILITY", "wireless gateway rejects GPIO edge configuration");
  check(remoteCall(master, "adc.read", R"({"pin":4,"samples":4})")["code"] ==
        "UNSUPPORTED_CAPABILITY", "wireless gateway rejects local ADC sampling parameters");
  for (const char* motion_op : {"motor.write", "stepper.move", "esc.arm"})
    check(remoteCall(master, motion_op)["code"] == "UNSUPPORTED_OPERATION", "actuator motion stays local");
  check(remoteCall(master, "device.info")["data"]["response"]["data"]["boot_id"] == "native-test-boot",
        "remote identity comes from remote core");
  check(remoteCall(master, "session.open")["data"]["response"]["ok"] == true, "remote session opens");
  check(call(remote, "session.open", "{}", "usb")["code"] == "DEVICE_BUSY", "slave USB and wireless share ownership");
  auto screen = remoteCall(master, "display.begin");
  check(screen["data"]["response"]["ok"] == true && screen["data"]["response"]["data"]["width"] == 160 &&
        remote_hw.display_active && !master_hw.display_active, "wireless display initializes only saved slave wiring");
  check(remoteCall(master, "display.text", R"({"text":"\u4e3b\u673a\u6587\u5b57","x":4,"y":4,"color":65535})")["data"]["response"]["data"]["physical_verified"] == false,
        "remote Unicode text remains commanded and physically unverified");
  const auto saved_slots = remote_hw.page_slots;
  const auto saved_state = remote_hw.state;
  auto turned = remoteCall(master, "display.rotation", R"({"rotation":0})");
  check(turned["data"]["response"]["ok"] == true && turned["data"]["response"]["data"]["rotation"] == 0 &&
        turned["data"]["response"]["data"]["width"] == 128 && turned["data"]["response"]["data"]["height"] == 160 &&
        turned["data"]["response"]["data"]["physical_verified"] == false && remote_hw.display.rotation == 0 &&
        master_hw.display_rotations == 0, "wireless rotation reaches only slave runtime display");
  check(remoteCall(master, "pages.show", R"({"id":"home"})")["data"]["response"]["code"] == "CONFIG_INVALID",
        "remote landscape page cannot render on portrait canvas");
  check(remoteCall(master, "display.rotation", R"({"rotation":true})")["data"]["response"]["code"] == "INVALID_ARGUMENT",
        "remote rotation preserves strict integer validation");
  check(remoteCall(master, "display.rotation", R"({"rotation":1})")["data"]["response"]["ok"] == true,
        "remote runtime display can return to landscape");
  check(remoteCall(master, "pages.info")["data"]["response"]["data"]["saved"] == true, "remote saved page info");
  check(remoteCall(master, "pages.show", R"({"id":"home"})")["data"]["response"]["data"]["id"] == "home", "remote page switch");
  check(remoteCall(master, "pages.text", R"({"id":"message","text":"wireless text"})")["data"]["response"]["ok"] == true &&
        remote_hw.text_commands.back() == "wireless text", "remote page text updates current widget");
  check(remoteCall(master, "pages.show", R"({"id":"missing"})")["data"]["response"]["code"] == "DEVICE_NOT_FOUND", "unknown remote page rejected");
  check(remoteCall(master, "display.text", R"({"text":"bad\u0001","x":4,"y":4,"color":65535})")["data"]["response"]["code"] == "INVALID_ARGUMENT", "control text rejected");
  const int before_persistent = master_hw.sends;
  check(remoteCall(master, "pages.upload.begin")["code"] == "UNSUPPORTED_OPERATION" &&
        remoteCall(master, "pages.startup")["code"] == "UNSUPPORTED_OPERATION" &&
        remoteCall(master, "config.apply")["code"] == "UNSUPPORTED_OPERATION" && master_hw.sends == before_persistent,
        "remote screen never opens persistent configuration operations");
  check(remote_hw.state == saved_state && remote_hw.page_slots == saved_slots, "runtime remote display leaves saved models unchanged");
  check(remoteCall(master, "display.release")["data"]["response"]["ok"] == true && !remote_hw.display_active, "remote display release");
  auto light = remoteCall(master, "led.set", R"({"red":0,"green":8,"blue":0})");
  check(light["data"]["response"]["ok"] == true && remote_hw.led[1] == 8,
        "wireless RGB command reaches the slave");
  check(master_hw.led[1] == 0 && light["data"]["response"]["data"]["state"] == "commanded" &&
        light["data"]["response"]["data"]["physical_verified"] == false,
        "master RGB unchanged and remote reply never claims physical verification");
  check(remoteCall(master, "led.set", R"({"red":33,"green":0,"blue":0})")["data"]["response"]["code"] == "INVALID_ARGUMENT",
        "wireless keeps existing RGB brightness limit");
  remote_hw.output_ok = false;
  check(remoteCall(master, "led.off")["data"]["response"]["code"] == "HARDWARE_ERROR",
        "RGB driver failures remain visible");
  remote_hw.output_ok = true;
  check(remoteCall(master, "led.off")["data"]["response"]["ok"] == true && remote_hw.led[1] == 0,
        "remote RGB off");
  auto result = remoteCall(master, "gpio.setup", R"({"pin":12,"mode":"output"})");
  check(result["data"]["response"]["ok"] == true, "remote setup");
  check(remoteCall(master, "gpio.write", R"({"pin":12,"value":1})")["ok"] == true && remote_hw.digital[12] == 1,
        "command changes only slave hardware");
  check(master_hw.digital[12] == 0, "master GPIO stays unchanged");
  check(remoteCall(master, "gpio.setup", R"({"pin":3,"mode":"output"})")["data"]["response"]["code"] == "PIN_RESERVED",
        "remote pin protection preserved");
  remoteCall(master, "gpio.setup", R"({"pin":1,"mode":"input"})");
  check(remoteCall(master, "adc.read", R"({"pin":1})")["data"]["response"]["data"]["raw"] == 1234,
        "remote ADC1 sample");
  const auto sends_before_adc2 = master_hw.sends;
  check(remoteCall(master, "adc.read", R"({"pin":11})")["code"] == "UNSUPPORTED_CAPABILITY" &&
        master_hw.sends == sends_before_adc2, "ADC2 excluded before radio dispatch");
  remoteCall(master, "gpio.setup", R"({"pin":17,"mode":"pwm"})");
  check(remoteCall(master, "pwm.write", R"({"pin":17,"duty":35})")["data"]["response"]["ok"] == true && remote_hw.pwm[17] == 35,
        "remote PWM");
  remoteCall(master, "session.close");
  check(remote_hw.modes[12] == ai_maker::PinMode::Unset && remote_hw.pwm[17] == 0,
        "remote close releases pins and PWM");
  remoteCall(master, "session.open");
  remoteCall(master, "led.set", R"({"red":0,"green":0,"blue":5})");
  remoteCall(master, "display.begin");
  remoteCall(master, "display.rotation", R"({"rotation":0})");
  remoteCall(master, "gpio.setup", R"({"pin":12,"mode":"output"})");
  remoteCall(master, "gpio.write", R"({"pin":12,"value":1})");
  remote.tick(6000);
  check(remote_hw.modes[12] == ai_maker::PinMode::Unset, "slave releases output without stop packet on expiry");
  check(remote_hw.led == std::array<int, 3>{{0, 0, 0}}, "slave extinguishes RGB without stop packet on expiry");
  check(!remote_hw.display_active, "slave releases remote screen on lease expiry");
  check(call(remote, "device.status")["data"]["display"]["rotation"] == 1,
        "wireless lease expiry clears runtime orientation");
  master_hw.connected = false;
  const int before_timeout = master_hw.sends;
  check(remoteCall(master, "gpio.write", R"({"pin":12,"value":0})")["code"] == "WIRELESS_TIMEOUT" &&
        master_hw.sends == before_timeout + 1, "unknown-result timeout is not retried");
  master_hw.connected = true; master_hw.malformed = true;
  check(remoteCall(master, "device.info")["code"] == "WIRELESS_PROTOCOL_ERROR", "malformed remote response rejected");
  master_hw.malformed = false; master_hw.oversized = true;
  check(remoteCall(master, "device.info")["code"] == "RESPONSE_TOO_LARGE", "nested USB response stays bounded");
  master_hw.oversized = false; master_hw.role = "slave";
  check(remoteCall(master, "device.info")["data"]["response"]["ok"] == true, "slave can initiate wireless identity requests");
  master_hw.role = "off";
  check(remoteCall(master, "device.info")["code"] == "WIRELESS_NOT_READY", "off role cannot forward requests");
  std::cout << "Wireless core: capability, pairing, real dual-core IO, ownership, lease and no-retry passed\n";
}
