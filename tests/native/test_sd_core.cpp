// Production protocol/core with simulated electrical hardware, never a real SD.
#include "device_core.h"
#include "fake_hardware.h"
#include <functional>
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void require(bool ok, const std::string& why) { if (!ok) throw std::runtime_error(why); }
std::string json(JsonVariantConst v) { std::string s; serializeJson(v, s); return s; }
const std::string defaults = R"({"clk":1,"cmd":8,"d0":13,"d1":2,"d2":9,"d3":12,"cd":5,"frequency_khz":20000})";
std::string field(const char* name, const std::string& value) {
  // Preserve lexical numeric types such as 8.0 instead of normalizing to 8.
  std::string result = defaults;
  const auto start = result.find(std::string("\"") + name + "\":") + std::string(name).size() + 3;
  const auto end = result.find_first_of(",}", start);
  result.replace(start, end - start, value); return result;
}
class SdHardware : public FakeHardware {
 public:
  bool available = true, cleanup_ok = true;
  unsigned probes = 0, cleanups = 0;
  uint32_t clock_ms = 0, probe_ms = 0;
  ai_maker::SdSpec last;
  ai_maker::SdSnapshot result;
  SdHardware() {
    result.tested = true; result.present = 1; result.initialized = result.read_ok = true;
    result.card_type = "sd"; result.capacity_bytes = uint64_t{64} * 1024 * 1024 * 1024;
    result.sector_size = 512; result.sector0_crc32 = 0x12345678;
  }
  bool sdAvailable() const override { return available; }
  uint32_t monotonicMs() const override { return clock_ms; }
  ai_maker::SdSnapshot probeSd(const ai_maker::SdSpec& spec) override { ++probes; last = spec; clock_ms += probe_ms; return result; }
  bool releaseSd() override { ++cleanups; return cleanup_ok; }
};
struct Link {
  SdHardware hw;
  ai_maker::DeviceCore core{hw};
  std::string session = "sd-test";
  uint32_t now = 100;
  Link() { core.begin(); }
  JsonDocument call(const std::string& op, const std::string& args = "{}") {
    JsonDocument request, parsed, reply; deserializeJson(parsed, args);
    request["kind"] = "request"; request["protocol_version"] = 1; request["request_id"] = "sd-test";
    request["session_id"] = session; request["op"] = op;
    std::string wire = json(request.as<JsonVariantConst>());
    wire.pop_back(); wire += ",\"args\":" + args + "}";
    require(!deserializeJson(reply, core.process(wire, now)), "valid response");
    return reply;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto r = call(op, args); require(r["ok"] == true, op + ": " + r["code"].as<std::string>()); return r;
  }
  void error(const std::string& op, const std::string& args, const char* code) {
    auto r = call(op, args); require(r["ok"] == false && r["code"] == code, op + " must reject " + args + " with " + code + ", got " + r["code"].as<std::string>());
  }
};
void status_and_capabilities_never_touch_card() {
  Link l;
  auto info = l.ok("device.info"); require(info["data"]["capabilities"]["sd_probe"] == true && info["data"]["capabilities"]["sd_files"] == false, "precise capability");
  l.session.clear(); auto status = l.ok("sd.status");
  require(status["data"]["tested"] == false && status["data"]["present"].isNull(), "untested is not missing card");
  require(l.hw.probes == 0 && l.hw.cleanups == 0 && l.hw.saves == 0, "public queries have no IO");
  l.error("sd.probe", defaults, "SESSION_REQUIRED");
  l.hw.available = false; l.error("sd.status", "{}", "UNSUPPORTED_CAPABILITY");
}
void strict_arguments_precede_io() {
  Link l; l.ok("session.open");
  for (const auto& args : {"{}", "{\"extra\":1}"}) l.error("sd.probe", args, "INVALID_ARGUMENT");
  for (const auto& pair : std::vector<std::pair<const char*, const char*>>{
      {"clk", "true"}, {"cmd", "8.0"}, {"d0", "\"13\""}, {"cd", "-2"},
      {"d1", "1"}, {"clk", "0"}, {"clk", "19"}, {"clk", "26"},
      {"frequency_khz", "399"}, {"frequency_khz", "20001"}, {"frequency_khz", "true"}})
    l.error("sd.probe", field(pair.first, pair.second), "INVALID_ARGUMENT");
  l.error("sd.probe", field("clk", std::to_string(ai_maker::kBuiltinRgbPin)), "INVALID_ARGUMENT");
  l.error("sd.status", R"({"extra":1})", "INVALID_ARGUMENT");
  l.error("sd.release", R"({"extra":1})", "INVALID_ARGUMENT");
  require(l.hw.probes == 0 && l.hw.saves == 0, "invalid requests never initialize card or persist");
  l.session = "other"; l.error("sd.probe", defaults, "SESSION_REQUIRED");
}
void successful_probe_is_transient_and_preserves_report() {
  Link l; l.ok("session.open"); auto r = l.ok("sd.probe", defaults);
  auto d = r["data"];
  require(d["read_ok"] == true && d["cleanup_ok"] == true && d["pins_claimed"] == false, "probe releases GPIOs");
  require(d["capacity_bytes"].as<uint64_t>() == uint64_t{64} * 1024 * 1024 * 1024 && d["sector0_crc32"] == 0x12345678, "64-bit capacity and CRC survive protocol");
  require(d["pins"]["clk"] == 1 && d["pins"]["cd"] == 5 && l.hw.last.frequency_khz == 20000, "reference PCB pinmap");
  require(d["filesystem_mounted"] == false && d["physical_verified"] == false, "no filesystem or physical claim");
  l.ok("gpio.setup", R"({"pin":1,"mode":"input"})");
  l.ok("gpio.release", R"({"pin":1})");
  l.ok("sd.probe", field("cd", "-1")); require(l.hw.last.cd == -1, "optional CD explicit");
  auto before = l.hw.probes; l.session.clear(); auto cached = l.ok("sd.status");
  require(cached["data"]["read_ok"] == true && l.hw.probes == before && l.hw.saves == 0, "cached status retains result without IO or save");
}
void current_gpio_and_old_pcb_display_conflicts_are_rejected() {
  Link l; l.ok("session.open"); l.ok("gpio.setup", R"({"pin":1,"mode":"input"})");
  l.error("sd.probe", defaults, "RESOURCE_CONFLICT"); l.ok("gpio.release", R"({"pin":1})");
  l.ok("maintenance.enter");
  l.ok("config.apply", R"({"expected_revision":0,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7789_240x320","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":-1,"rotation":1,"invert":true,"brightness":100}}})");
  l.ok("maintenance.exit"); l.error("sd.probe", defaults, "RESOURCE_CONFLICT");
  require(l.hw.probes == 0, "occupied signals cannot reach driver");
}
void reference_pcb_display_coexists_with_sd() {
  Link l; l.ok("session.open"); l.ok("maintenance.enter");
  l.ok("config.apply", R"({"expected_revision":0,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7789_240x320","sck":10,"mosi":11,"cs":14,"dc":21,"rst":7,"backlight":6,"rotation":1,"invert":true,"brightness":60}}})");
  l.ok("maintenance.exit"); l.ok("display.begin");
  l.ok("sd.probe", defaults); require(l.hw.display_active && l.hw.probes == 1, "reference SD and TFT signals do not overlap");
}
void failures_are_diagnostic_reports_not_fake_success() {
  Link l; l.ok("session.open");
  for (const auto* error : {"NO_CARD", "SD_HOST_FAILED", "SD_INIT_FAILED", "SD_READ_FAILED", "DMA_ALLOCATION_FAILED"}) {
    l.hw.result = {}; l.hw.result.tested = true; l.hw.result.error = error;
    auto r = l.ok("sd.probe", defaults);
    require(r["data"]["read_ok"] == false && r["data"]["error"] == error && r["data"]["pins_claimed"] == false, "failed probe is visible and released");
  }
}
void failed_cleanup_retains_claim_until_successful_release() {
  Link l; l.ok("session.open"); l.hw.result.cleanup_ok = false; l.hw.result.error = "SD_CLEANUP_FAILED";
  auto r = l.ok("sd.probe", defaults); require(r["data"]["pins_claimed"] == true, "failed cleanup retains ownership");
  l.error("sd.probe", defaults, "RESOURCE_CONFLICT");
  l.error("gpio.setup", R"({"pin":1,"mode":"output"})", "RESOURCE_CONFLICT");
  const bool legacy = l.ok("device.info")["data"]["capabilities"]["session_pin_claims"] != true;
  l.hw.cleanup_ok = false;
  if (legacy) l.error("maintenance.enter", "{}", "HARDWARE_ERROR");
  l.error("audio.configure", R"({"bclk":1,"ws":16,"din":17,"dout":42,"sd":38,"mic_channel":"left","volume":20})", "RESOURCE_CONFLICT");
  l.error("sd.release", "{}", "HARDWARE_ERROR");
  l.error("outputs.stop", "{}", "HARDWARE_ERROR");
  l.hw.cleanup_ok = true; auto released = l.ok("sd.release");
  require(released["data"]["cleanup_ok"] == true && released["data"]["pins_claimed"] == false, "explicit retry releases pins");
  if (legacy) l.ok("maintenance.exit");
  l.ok("gpio.setup", R"({"pin":1,"mode":"input"})");
}
void expiry_and_close_retry_cleanup_without_losing_claims() {
  Link l; l.ok("session.open"); l.hw.result.cleanup_ok = false; l.hw.cleanup_ok = false;
  l.ok("sd.probe", defaults); l.now += ai_maker::kLeaseMs; l.core.tick(l.now);
  auto status = l.ok("sd.status"); require(status["data"]["pins_claimed"] == true, "lease expiry does not abandon failed resources");
  l.error("session.open", "{}", "HARDWARE_ERROR");
  l.hw.cleanup_ok = true; l.ok("session.open");
  require(l.ok("sd.status")["data"]["pins_claimed"] == false, "next session cleans resources before ownership transfer");
  l.hw.result.cleanup_ok = true; l.ok("sd.probe", defaults); l.ok("session.close");
  l.ok("sd.status");
}
void maintenance_blocks_probe_but_not_cached_status_or_cleanup() {
  Link l; l.ok("session.open"); l.ok("maintenance.enter");
  l.error("sd.probe", defaults, "MAINTENANCE_REQUIRED");
  l.ok("sd.status"); l.ok("sd.release"); require(l.hw.probes == 0, "maintenance cannot drive SD signals");
}
void slow_probe_preserves_lease_across_clock_wrap() {
  Link l; l.ok("session.open"); l.hw.clock_ms = 0xffffff00U; l.hw.probe_ms = 9000;
  l.ok("sd.probe", defaults); l.now += 9000; l.core.tick(l.now);
  l.ok("session.heartbeat");
  l.now += ai_maker::kLeaseMs; l.core.tick(l.now);
  l.error("session.heartbeat", "{}", "SESSION_REQUIRED");
}
}  // namespace
int main(int argc, char** argv) {
  if (argc == 2 && std::string(argv[1]) == "--stdio") {
    // SDK integration process: deterministic simulated card, no serial/GPIO.
    Link link;
    const auto start = std::chrono::steady_clock::now();
    std::string line;
    while (std::getline(std::cin, line)) {
      const auto now = static_cast<uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
          std::chrono::steady_clock::now() - start).count());
      link.core.tick(now);
      std::cout << link.core.process(line, now) << std::endl;
    }
    return 0;
  }
  const std::vector<std::pair<const char*, std::function<void()>>> cases = {
    {"status/capabilities", status_and_capabilities_never_touch_card}, {"strict arguments", strict_arguments_precede_io},
    {"transient probe", successful_probe_is_transient_and_preserves_report}, {"occupied signals", current_gpio_and_old_pcb_display_conflicts_are_rejected},
    {"reference PCB coexistence", reference_pcb_display_coexists_with_sd}, {"diagnostic failures", failures_are_diagnostic_reports_not_fake_success},
    {"cleanup retention", failed_cleanup_retains_claim_until_successful_release}, {"lease/close cleanup", expiry_and_close_retry_cleanup_without_losing_claims},
    {"maintenance", maintenance_blocks_probe_but_not_cached_status_or_cleanup},
    {"slow probe lease", slow_probe_preserves_lease_across_clock_wrap}};
  unsigned failures = 0;
  for (const auto& c : cases) try { c.second(); std::cout << "PASS SD " << c.first << '\n'; }
    catch (const std::exception& e) { ++failures; std::cerr << "FAIL SD " << c.first << ": " << e.what() << '\n'; }
  std::cout << cases.size() << " SD core groups, " << failures << " failures\n"; return failures ? 1 : 0;
}
