// Branch-specific cross-peripheral regression: SD probes and wireless LED leases.
#include "device_core.h"
#include "fake_hardware.h"
#include <iostream>
#include <stdexcept>

namespace {
void check(bool value, const std::string& message) { if (!value) throw std::runtime_error(message); }
class SdWirelessHardware : public FakeHardware {
 public:
  bool cleanup_ok = true;
  bool probe_cleanup_ok = true;
  unsigned probes = 0, indicator_saves = 0;
  std::string indicator;
  bool wirelessAvailable() const override { return true; }
  bool sdAvailable() const override { return true; }
  std::string wirelessStatus() const override { return R"({"role":"master","ready":true})"; }
  std::string loadWirelessIndicator() override { return indicator; }
  bool saveWirelessIndicator(const std::string& value) override { ++indicator_saves; indicator = value; return true; }
  ai_maker::SdSnapshot probeSd(const ai_maker::SdSpec&) override {
    ++probes; ai_maker::SdSnapshot result;
    result.tested = result.initialized = result.read_ok = true;
    result.present = 1; result.card_type = "sd"; result.sector_size = 512;
    result.capacity_bytes = uint64_t{32} * 1024 * 1024 * 1024;
    result.cleanup_ok = probe_cleanup_ok;
    if (!probe_cleanup_ok) result.error = "SD_CLEANUP_FAILED";
    return result;
  }
  bool releaseSd() override { return cleanup_ok; }
};
struct Link {
  SdWirelessHardware hw;
  ai_maker::DeviceCore core{hw};
  Link() { core.begin(); ok("session.open"); }
  JsonDocument call(const std::string& op, const std::string& args = "{}") {
    JsonDocument request, data, response;
    check(!deserializeJson(data, args), "valid test args");
    request["kind"] = "request"; request["protocol_version"] = 1;
    request["request_id"] = "sd-wireless"; request["session_id"] = "test";
    request["op"] = op; request["args"] = data;
    std::string wire; serializeJson(request, wire);
    check(!deserializeJson(response, core.process(wire, 100)), "valid response");
    return response;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto r = call(op, args); check(r["ok"] == true, op + " rejected: " + r["code"].as<std::string>()); return r;
  }
  void error(const std::string& op, const std::string& args, const char* expected) {
    auto r = call(op, args);
    check(r["ok"] == false && r["code"] == expected, op + " expected " + expected + ", got " + r["code"].as<std::string>());
  }
};
const char* defaults = R"({"clk":1,"cmd":8,"d0":13,"d1":2,"d2":9,"d3":12,"cd":5,"frequency_khz":20000})";
std::string indicator(int pin) { return "{\"mode\":\"gpio\",\"pin\":" + std::to_string(pin) + "}"; }

void indicator_rejects_sd_on_each_shared_signal() {
  for (int pin : {1, 8, 13, 2, 9, 12, 5}) {
    Link l; l.ok("maintenance.enter");
    l.ok("wireless.indicator.configure", indicator(pin)); l.ok("maintenance.exit");
    l.error("sd.probe", defaults, "RESOURCE_CONFLICT");
    check(l.hw.probes == 0, "indicator conflict must precede card I/O");
    l.ok("maintenance.enter"); l.ok("wireless.indicator.configure", R"({"mode":"off"})");
    l.ok("maintenance.exit"); l.ok("sd.probe", defaults);
    check(l.hw.probes == 1, "probe allowed once indicator releases shared GPIO");
  }
}

void failed_sd_cleanup_prevents_reverse_indicator_claim() {
  Link l; l.hw.probe_cleanup_ok = l.hw.cleanup_ok = false;
  auto report = l.ok("sd.probe", defaults);
  check(report["data"]["pins_claimed"] == true, "failed cleanup retains SD lease");
  l.error("maintenance.enter", "{}", "HARDWARE_ERROR");
  check(l.ok("device.status")["data"]["maintenance"] == true, "maintenance still records cleanup fault");
  const auto before = l.hw.indicator_saves;
  for (int pin : {1, 8, 13, 2, 9, 12, 5})
    l.error("wireless.indicator.configure", indicator(pin), "RESOURCE_CONFLICT");
  check(l.hw.indicator_saves == before, "rejected claims must not write indicator NVS");
  l.ok("wireless.indicator.configure", indicator(18));
  check(l.hw.indicator_saves == before + 1, "unrelated indicator GPIO remains configurable");
  l.hw.cleanup_ok = true; l.ok("sd.release");
  l.ok("wireless.indicator.configure", indicator(1));
  check(l.hw.indicator_saves == before + 2, "explicit successful cleanup frees SD GPIO for indicator");
}

void nonoverlapping_indicator_and_optional_cd_coexist() {
  Link l; l.ok("maintenance.enter"); l.ok("wireless.indicator.configure", indicator(5));
  l.ok("maintenance.exit");
  l.ok("sd.probe", R"({"clk":1,"cmd":8,"d0":13,"d1":2,"d2":9,"d3":12,"cd":-1,"frequency_khz":20000})");
  check(l.hw.probes == 1 && l.ok("wireless.status")["data"]["indicator"]["pin"] == 5,
      "unused optional CD cannot block independent wireless output");
}
}  // namespace

int main() {
  try {
    indicator_rejects_sd_on_each_shared_signal();
    failed_sd_cleanup_prevents_reverse_indicator_claim();
    nonoverlapping_indicator_and_optional_cd_coexist();
    std::cout << "PASS SD/wireless mutual conflicts, failed-cleanup ownership, independent pins and recovery\n";
    return 0;
  } catch (const std::exception& error) { std::cerr << "FAIL SD/wireless: " << error.what() << '\n'; return 1; }
}
