#include "device_core.h"
#include "fake_hardware.h"
#include <iostream>
#include <stdexcept>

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
  check(call(legacy, "wireless.status", "{}", "")["code"] == "UNSUPPORTED_CAPABILITY",
        "legacy status must explicitly reject unavailable wireless");
  FakeHardware remote_hw;
  ai_maker::DeviceCore remote(remote_hw); remote.begin();
  WirelessHardware master_hw; master_hw.remote = &remote;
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
  check(remoteCall(master, "device.info")["data"]["response"]["data"]["boot_id"] == "native-test-boot",
        "remote identity comes from remote core");
  check(remoteCall(master, "session.open")["data"]["response"]["ok"] == true, "remote session opens");
  check(call(remote, "session.open", "{}", "usb")["code"] == "DEVICE_BUSY", "slave USB and wireless share ownership");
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
  remoteCall(master, "gpio.setup", R"({"pin":12,"mode":"output"})");
  remoteCall(master, "gpio.write", R"({"pin":12,"value":1})");
  remote.tick(6000);
  check(remote_hw.modes[12] == ai_maker::PinMode::Unset, "slave releases output without stop packet on expiry");
  master_hw.connected = false;
  const int before_timeout = master_hw.sends;
  check(remoteCall(master, "gpio.write", R"({"pin":12,"value":0})")["code"] == "WIRELESS_TIMEOUT" &&
        master_hw.sends == before_timeout + 1, "unknown-result timeout is not retried");
  master_hw.connected = true; master_hw.malformed = true;
  check(remoteCall(master, "device.info")["code"] == "WIRELESS_PROTOCOL_ERROR", "malformed remote response rejected");
  master_hw.malformed = false; master_hw.oversized = true;
  check(remoteCall(master, "device.info")["code"] == "RESPONSE_TOO_LARGE", "nested USB response stays bounded");
  master_hw.oversized = false; master_hw.role = "slave";
  check(remoteCall(master, "device.info")["code"] == "UNSUPPORTED_CAPABILITY", "slave cannot forward recursively");
  std::cout << "Wireless core: capability, pairing, real dual-core IO, ownership, lease and no-retry passed\n";
}
