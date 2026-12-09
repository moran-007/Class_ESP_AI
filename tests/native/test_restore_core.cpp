#include "device_core.h"
#include "fake_hardware.h"

#include <algorithm>
#include <cstdio>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
void require(bool condition, const std::string& message) {
  if (!condition) throw std::runtime_error(message);
}
std::string json(JsonVariantConst value) {
  std::string result; serializeJson(value, result); return result;
}
const std::string restore_args = R"({"keep_wifi":true,"boot_original":false})";
const std::string original_args = R"({"keep_wifi":false,"boot_original":true})";
const std::string screen_config = R"({"schema_version":1,"servos":[{"name":"arm","pin":14,"min_angle":30,"max_angle":150,"min_pulse_us":1000,"max_pulse_us":2000}],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}})";
const std::string page_project = R"({"schema_version":1,"width":160,"height":128,"pages":[{"id":"home","background":0,"widgets":[{"id":"label","type":"text","x":8,"y":8,"text":"saved page","color":65535}]}],"images":[]})";
const std::string page_program = R"({"schema_version":2,"config":{"schema_version":1,"servos":[{"name":"arm","pin":14,"min_angle":30,"max_angle":150,"min_pulse_us":1000,"max_pulse_us":2000}],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}},"variables":[{"name":"count","start":0,"step":1,"interval_ms":1000}],"pages":[{"id":"page1","steps":[{"op":"display.fill","args":{"color":0}},{"op":"display.value","args":{"name":"count","x":8,"y":32,"width":140,"height":20,"color":65535,"background":0}}]}],"steps":[{"op":"servo.move","args":{"device":"arm","angle":90}},{"op":"led.set","args":{"red":8,"green":0,"blue":0}},{"op":"pages.show","args":{"id":"page1"}}]})";

class ResetHardware : public FakeHardware {
 public:
  bool reset_available = true, recovery_available = true;
  bool validate_ok = true, select_ok = true, reset_ok = true;
  bool partial_reset_failure = false, display_release_ok = true, wifi_stop_ok = true;
  bool restart_scheduled = false, selected_original = false, last_keep_wifi = false;
  size_t reset_calls = 0, restart_calls = 0, wifi_starts = 0, wifi_samples = 0, wifi_writes = 0;
  std::string wifi_stored = R"({"ssid":"test-classroom","password":"test-only-secret"})";
  std::string wifi_ssid, wifi_ip = "192.0.2.2";
  std::vector<std::string> events;

  bool userDataResetAvailable() const override { return reset_available; }
  bool recoveryBootAvailable() const override { return recovery_available; }
  bool validateOriginalFirmware() override { events.push_back("validate_original"); return validate_ok; }
  bool selectOriginalFirmware() override {
    events.push_back("select_original");
    if (!select_ok) return false;
    selected_original = true; return true;
  }
  bool resetUserData(bool keep_wifi) override {
    events.push_back("reset_data"); ++reset_calls; last_keep_wifi = keep_wifi;
    if (!reset_ok) {
      if (partial_reset_failure) { state.clear(); page_slots[0].clear(); }
      return false;
    }
    state.clear(); program_state.clear(); page_slots.fill("");
    if (!keep_wifi) wifi_stored.clear();
    return true;
  }
  void scheduleRestart() override { events.push_back("schedule_restart"); ++restart_calls; restart_scheduled = true; }
  bool releaseDisplay() override {
    events.push_back("release_display");
    return display_release_ok && FakeHardware::releaseDisplay();
  }
  bool writeLed(int red, int green, int blue) override {
    events.push_back(red || green || blue ? "led_on" : "led_off");
    return FakeHardware::writeLed(red, green, blue);
  }
  void releasePin(int pin) override { events.push_back("release_pin"); FakeHardware::releasePin(pin); }
  bool wifiAvailable() const override { return true; }
  bool loadWifi(std::string& value) override { value = wifi_stored; return true; }
  bool saveWifi(const std::string& value) override { ++wifi_writes; wifi_stored = value; return true; }
  bool startWifi(const std::string& ssid, const std::string&) override {
    events.push_back("start_wifi"); ++wifi_starts; wifi_ssid = ssid; return true;
  }
  bool stopWifi() override {
    events.push_back("stop_wifi");
    if (!wifi_stop_ok) return false;
    wifi_ssid.clear(); return true;
  }
  std::string wifiIp(const std::string& ssid) override {
    ++wifi_samples; return wifi_ssid == ssid ? wifi_ip : "";
  }
  bool called(const char* event) const {
    return std::find(events.begin(), events.end(), event) != events.end();
  }
  size_t index(const char* event) const {
    const auto position = std::find(events.begin(), events.end(), event);
    require(position != events.end(), std::string("missing event: ") + event);
    return static_cast<size_t>(position - events.begin());
  }
};

class Link {
 public:
  ai_maker::DeviceCore core;
  uint32_t now = 100;
  std::string owner = "restore-owner";
  explicit Link(FakeHardware& hardware, bool open = true) : core(hardware) {
    core.begin(); if (open) ok("session.open");
  }
  JsonDocument call(const std::string& op, const std::string& args = "{}",
                    const std::string& session = "restore-owner") {
    JsonDocument request, body, response;
    require(!deserializeJson(body, args, DeserializationOption::NestingLimit(24)), "test args must be valid JSON");
    request["kind"] = "request"; request["protocol_version"] = 1;
    request["request_id"] = "restore-tests"; request["op"] = op;
    if (!session.empty()) request["session_id"] = session;
    request["args"].set(body.as<JsonVariantConst>());
    const auto output = core.process(json(request.as<JsonVariantConst>()), now);
    require(output.find("test-only-secret") == std::string::npos, "Wi-Fi secret must never be returned");
    require(!deserializeJson(response, output), "reply must be valid JSON");
    return response;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto response = call(op, args, owner);
    require(response["ok"].as<bool>(), op + ": " + response["code"].as<std::string>() + " / " + response["message"].as<std::string>());
    return response;
  }
  JsonDocument error(const std::string& op, const std::string& args, const char* code = nullptr,
                     const std::string& session = "restore-owner") {
    auto response = call(op, args, session);
    require(!response["ok"].as<bool>(), op + " must not report success");
    require(!response["code"].as<std::string>().empty(), "failed restore must provide an error code");
    if (code) require(response["code"] == code, op + " expected " + code + ", got " + response["code"].as<std::string>());
    return response;
  }
  void tick(uint32_t at) { now = at; core.tick(at); }
  JsonDocument status() { return ok("device.status"); }

  void prepareWorkingData() {
    ok("maintenance.enter");
    const auto revision = ok("config.get")["data"]["revision"].as<uint32_t>();
    ok("config.apply", "{\"expected_revision\":" + std::to_string(revision) + ",\"config\":" + screen_config + "}");
    ok("maintenance.exit");
    char checksum[9];
    std::snprintf(checksum, sizeof(checksum), "%08lx", static_cast<unsigned long>(ai_maker::pageCrc32(page_project)));
    auto upload = ok("pages.upload.begin", "{\"bytes\":" + std::to_string(page_project.size()) + ",\"crc32\":\"" + checksum + "\"}");
    const auto id = upload["data"]["upload_id"].as<std::string>();
    JsonDocument chunk; chunk["upload_id"] = id; chunk["offset"] = 0; chunk["data"] = ai_maker::encodePageBase64(page_project);
    ok("pages.upload.chunk", json(chunk.as<JsonVariantConst>()));
    ok("pages.upload.commit", "{\"upload_id\":\"" + id + "\"}");
    ok("pages.startup", R"({"id":"home","enabled":true})");
    ok("maintenance.enter");
    ok("program.save", "{\"program\":" + page_program + ",\"loop\":false,\"autostart\":true}");
    ok("maintenance.exit"); ok("program.start"); tick(101);
    require(status()["data"]["program"]["running"].as<bool>(), "fixture saved program is running");
  }
};

void success_reply(JsonDocument& response, bool keep_wifi, bool boot_original) {
  auto data = response["data"];
  require(data["restored"] == true && data["keep_wifi"].is<bool>() && data["keep_wifi"].as<bool>() == keep_wifi &&
          data["boot_original"].is<bool>() && data["boot_original"].as<bool>() == boot_original &&
          data["reboot_scheduled"] == true, "restore success returns exact options and scheduled reboot");
}

void capabilities_and_read_only_queries_never_restore() {
  ResetHardware hardware; Link link(hardware, false); hardware.events.clear();
  auto info = link.ok("device.info");
  require(info["data"]["capabilities"]["restore_defaults"] == true &&
          info["data"]["capabilities"]["recovery_boot"] == true, "reset and recovery capabilities are advertised independently");
  auto status = link.status();
  require(status["data"]["reset_pending"].is<bool>() && !status["data"]["reset_pending"].as<bool>(), "normal status has no reset pending");
  link.ok("config.get"); link.ok("program.info"); link.ok("pages.info");
  require(hardware.reset_calls == 0 && hardware.restart_calls == 0 && !hardware.called("validate_original"), "read-only diagnostics never clear or select firmware");
  FakeHardware unsupported; Link plain(unsupported);
  auto unsupported_info = plain.ok("device.info");
  require(unsupported_info["data"]["capabilities"]["restore_defaults"] == false &&
          unsupported_info["data"]["capabilities"]["recovery_boot"] == false, "base Hardware does not claim reset or recovery support");
}

void malformed_arguments_and_foreign_sessions_have_no_reset_side_effects() {
  ResetHardware hardware; Link link(hardware); link.prepareWorkingData();
  const auto state = hardware.state, saved_program = hardware.program_state;
  const auto pages = hardware.page_slots; hardware.events.clear();
  for (const auto* args : {"{}", R"({"keep_wifi":true})", R"({"boot_original":false})",
      R"({"keep_wifi":true,"boot_original":false,"extra":1})",
      R"({"keep_wifi":1,"boot_original":false})", R"({"keep_wifi":false,"boot_original":0})",
      R"({"keep_wifi":"true","boot_original":false})", R"({"keep_wifi":null,"boot_original":false})",
      R"({"keep_wifi":true,"boot_original":1.0})"}) {
    link.error("device.restore_defaults", args, "INVALID_ARGUMENT");
  }
  link.error("device.restore_defaults", "[]", "INVALID_REQUEST");
  link.error("device.restore_defaults", "null", "INVALID_REQUEST");
  link.error("device.restore_defaults", restore_args, "SESSION_REQUIRED", "other-owner");
  link.error("device.restore_defaults", restore_args, "SESSION_REQUIRED", "");
  require(hardware.reset_calls == 0 && hardware.restart_calls == 0 && hardware.events.empty(), "invalid restore never validates, cleans outputs, or changes storage");
  require(hardware.state == state && hardware.program_state == saved_program && hardware.page_slots == pages,
          "invalid arguments and wrong owner preserve all data");
  require(link.status()["data"]["program"]["running"].as<bool>(), "invalid restore does not interrupt the running program");
}

void unsupported_capabilities_reject_without_cleanup_or_clear() {
  for (bool missing_reset : {false, true}) {
    ResetHardware hardware; Link link(hardware); link.prepareWorkingData();
    hardware.reset_available = !missing_reset;
    hardware.recovery_available = missing_reset;
    const auto state = hardware.state, saved_program = hardware.program_state;
    hardware.events.clear();
    link.error("device.restore_defaults", missing_reset ? restore_args : original_args);
    require(hardware.events.empty() && hardware.reset_calls == 0 && hardware.restart_calls == 0,
            "unsupported restore performs no cleanup or hardware action");
    require(hardware.state == state && hardware.program_state == saved_program, "unsupported restore retains saved content");
  }
}

void validate_before_output_cleanup_and_reset_before_firmware_selection() {
  ResetHardware hardware; Link link(hardware); link.prepareWorkingData(); hardware.events.clear();
  auto response = link.ok("device.restore_defaults", original_args); success_reply(response, false, true);
  require(hardware.index("validate_original") < hardware.index("release_display") &&
          hardware.index("validate_original") < hardware.index("led_off") &&
          hardware.index("validate_original") < hardware.index("release_pin"), "original image is validated before output cleanup");
  require(hardware.index("release_display") < hardware.index("reset_data") &&
          hardware.index("led_off") < hardware.index("reset_data") &&
          hardware.index("release_pin") < hardware.index("reset_data") &&
          hardware.index("stop_wifi") < hardware.index("reset_data"), "all outputs and Wi-Fi stop before user storage clears");
  require(hardware.index("reset_data") < hardware.index("select_original") &&
          hardware.index("select_original") < hardware.index("schedule_restart"), "select original only after reset and schedule restart last");
  require(hardware.selected_original && hardware.restart_scheduled && hardware.reset_calls == 1 && hardware.restart_calls == 1,
          "successful original restore selects and schedules exactly once");
  require(hardware.state.empty() && hardware.program_state.empty() && hardware.page_slots[0].empty() && hardware.page_slots[1].empty(),
          "successful restore clears config, saved program, and both page slots");
  require(hardware.wifi_stored.empty() && hardware.pulse[14] == 0 && hardware.led[0] == 0 && !hardware.display_active,
          "options clear Wi-Fi and release physical output commands");
}

void keep_wifi_restore_works_during_maintenance_without_recovery_boot() {
  ResetHardware hardware; hardware.recovery_available = false;
  Link link(hardware); link.prepareWorkingData(); link.ok("maintenance.enter");
  const auto wifi = hardware.wifi_stored; hardware.events.clear();
  auto result = link.ok("device.restore_defaults", restore_args); success_reply(result, true, false);
  require(hardware.last_keep_wifi && hardware.wifi_stored == wifi, "keep_wifi is forwarded to reset implementation");
  require(!hardware.called("validate_original") && !hardware.called("select_original") && hardware.restart_calls == 1,
          "plain data restore does not require or select a recovery image");
  require(link.status()["data"]["reset_pending"] == true, "restore is accepted during maintenance and blocks further work pending restart");
}

void reset_pending_freezes_program_wifi_and_mutations_until_restart() {
  ResetHardware hardware; Link link(hardware); link.prepareWorkingData();
  link.ok("device.restore_defaults", restore_args);
  const auto saves = hardware.saves, program_saves = hardware.program_saves;
  const auto wifi_starts = hardware.wifi_starts, wifi_samples = hardware.wifi_samples, wifi_writes = hardware.wifi_writes;
  const auto display_writes = hardware.display_writes;
  hardware.events.clear(); hardware.wifi_ip.clear();
  link.tick(10101); link.tick(30101); link.tick(60101);
  auto status = link.status();
  require(status["data"]["reset_pending"] == true && !status["data"]["program"]["running"].as<bool>(), "pending state remains visible and autonomous program stays stopped");
  require(hardware.saves == saves && hardware.program_saves == program_saves && hardware.display_writes == display_writes &&
          hardware.wifi_starts == wifi_starts && hardware.wifi_samples == wifi_samples && hardware.wifi_writes == wifi_writes && hardware.events.empty(),
          "pending ticks never draw, reconnect, rewrite old RAM, or schedule a second restart");
  // A lease may expire while pending; the owner can explicitly open again.
  link.ok("session.open"); link.ok("session.heartbeat");
  for (const auto& operation : std::vector<std::pair<std::string, std::string>>{
       {"led.set", R"({"red":1,"green":0,"blue":0})"}, {"maintenance.enter", "{}"},
       {"maintenance.exit", "{}"}, {"program.start", "{}"}, {"program.clear", "{}"},
       {"wifi.clear", "{}"}, {"wifi.connect", R"({"ssid":"new-classroom","password":"test-only-secret"})"},
       {"gpio.setup", R"({"pin":12,"mode":"output"})"}, {"pages.clear", "{}"},
       {"config.apply", "{\"expected_revision\":0,\"config\":" + screen_config + "}"}}) {
    link.error(operation.first, operation.second, "DEVICE_RESTART_PENDING");
  }
  link.ok("device.info"); link.ok("config.get"); link.ok("pages.info"); link.ok("program.info");
  link.ok("session.close"); link.ok("session.open");
  require(hardware.saves == saves && hardware.program_saves == program_saves && hardware.wifi_writes == wifi_writes &&
          hardware.display_writes == display_writes && hardware.wifi_starts == wifi_starts,
          "allowed queries and session lifecycle do not restore stale storage or redraw the old default page");
  const auto retries_before = hardware.reset_calls;
  link.ok("device.restore_defaults", restore_args);
  require(hardware.reset_calls == retries_before + 1, "restore remains explicitly retryable while reset is pending");
}

void cleared_storage_cold_boot_has_no_program_pages_or_servo_mapping() {
  ResetHardware hardware; Link live(hardware); live.prepareWorkingData();
  live.ok("device.restore_defaults", original_args);
  const auto saves = hardware.saves, program_saves = hardware.program_saves;
  hardware.events.clear(); hardware.restart_scheduled = false;
  Link cold(hardware, false); cold.tick(100); cold.tick(5100);
  auto status = cold.status(); auto config = cold.ok("config.get");
  require(status["data"]["reset_pending"] == false && status["data"]["maintenance"] == false &&
          status["data"]["storage_fault"] == false, "fresh core has no pending flag or false storage fault");
  require(!status["data"]["program"]["saved"].as<bool>() && !status["data"]["program"]["running"].as<bool>() &&
          !status["data"]["pages"]["saved"].as<bool>() && !status["data"]["standalone_active"].as<bool>(), "cleared program and page project do not return after reboot");
  require(config["data"]["config"]["servos"].as<JsonArrayConst>().size() == 0 &&
          !status["data"]["display"]["configured"].as<bool>() && hardware.pulse[14] == 0,
          "cold boot restores empty teaching config and never drives old servo mapping");
  require(hardware.saves == saves && hardware.program_saves == program_saves && !hardware.restart_scheduled,
          "cold boot does not repopulate cleared working data or reschedule restore");
}

void invalid_original_image_keeps_program_and_storage_untouched() {
  ResetHardware hardware; Link link(hardware); link.prepareWorkingData(); hardware.validate_ok = false;
  const auto state = hardware.state, program_state = hardware.program_state;
  const auto pages = hardware.page_slots; hardware.events.clear();
  link.error("device.restore_defaults", original_args);
  require(hardware.events == std::vector<std::string>{"validate_original"}, "invalid image is rejected before outputs or storage change");
  require(hardware.state == state && hardware.program_state == program_state && hardware.page_slots == pages &&
          hardware.reset_calls == 0 && hardware.restart_calls == 0 && hardware.display_active && hardware.pulse[14] != 0,
          "invalid original image preserves existing running device");
  require(link.status()["data"]["reset_pending"] == false, "validation failure does not claim pending success");
}

void output_or_wifi_cleanup_failure_never_clears_or_schedules() {
  for (bool wifi_failure : {false, true}) {
    ResetHardware hardware; Link link(hardware); link.prepareWorkingData();
    hardware.display_release_ok = wifi_failure; hardware.wifi_stop_ok = !wifi_failure;
    const auto state = hardware.state, program_state = hardware.program_state; hardware.events.clear();
    link.error("device.restore_defaults", original_args);
    require(hardware.called("validate_original") && !hardware.called("reset_data") &&
            !hardware.called("select_original") && !hardware.called("schedule_restart"), "failed cleanup does not clear data, select firmware, or restart");
    require(hardware.state == state && hardware.program_state == program_state, "cleanup failure preserves saved working data");
    require(link.status()["data"]["reset_pending"] == true && hardware.reset_calls == 0 && hardware.restart_calls == 0,
            "failed cleanup freezes pending work without claiming a scheduled reset");
  }
}

void partial_storage_failure_enters_fault_and_never_rewrites_old_ram() {
  ResetHardware hardware; Link link(hardware); link.prepareWorkingData();
  hardware.reset_ok = false; hardware.partial_reset_failure = true; hardware.events.clear();
  link.error("device.restore_defaults", original_args, "STORAGE_ERROR");
  require(hardware.reset_calls == 1 && !hardware.called("select_original") && !hardware.called("schedule_restart"),
          "partial storage reset fails before boot selection and restart");
  const auto stored_state = hardware.state, stored_program = hardware.program_state;
  const auto stored_pages = hardware.page_slots; const auto saves = hardware.saves, program_saves = hardware.program_saves;
  auto status = link.status();
  require(status["data"]["maintenance"] == true && status["data"]["storage_fault"] == true &&
          !status["data"]["program"]["running"].as<bool>(), "storage failure leaves faulted maintenance and stopped program");
  link.error("maintenance.exit", "{}", "DEVICE_RESTART_PENDING");
  link.tick(30101);
  require(link.status()["data"]["session_active"] == false, "failed reset does not extend the owner's lease");
  link.ok("session.open"); link.ok("session.close"); link.tick(60101);
  require(hardware.state == stored_state && hardware.program_state == stored_program && hardware.page_slots == stored_pages &&
          hardware.saves == saves && hardware.program_saves == program_saves && hardware.restart_calls == 0,
          "faulted tick, session close, and maintenance exit never write stale RAM into partially cleared storage");
  hardware.reset_ok = true; hardware.partial_reset_failure = false;
  link.ok("session.open"); auto retry = link.ok("device.restore_defaults", restore_args);
  success_reply(retry, true, false);
  require(hardware.reset_calls == 2 && hardware.restart_calls == 1, "explicit retry can finish a failed reset");
}

void boot_selection_failure_reports_failure_without_scheduled_restart() {
  ResetHardware hardware; Link link(hardware); link.prepareWorkingData(); hardware.select_ok = false; hardware.events.clear();
  link.error("device.restore_defaults", original_args);
  require(hardware.index("validate_original") < hardware.index("reset_data") &&
          hardware.index("reset_data") < hardware.index("select_original"), "selection failure occurs only after validated reset");
  require(!hardware.called("schedule_restart") && hardware.restart_calls == 0 && !hardware.selected_original,
          "failed boot selection never schedules or claims original selection");
  require(hardware.state.empty() && hardware.program_state.empty(), "selection error does not undo completed user reset with stale data");
  hardware.events.clear(); const auto saves = hardware.saves, program_saves = hardware.program_saves;
  link.tick(30101);
  require(link.status()["data"]["session_active"] == false, "failed boot selection does not extend the owner's lease");
  link.ok("session.open"); link.ok("session.close");
  require(hardware.state.empty() && hardware.program_state.empty() && hardware.saves == saves && hardware.program_saves == program_saves,
          "post-selection failure does not resurrect old working data");
}
}  // namespace

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
    {"capabilities_and_read_only_queries_never_restore", capabilities_and_read_only_queries_never_restore},
    {"malformed_arguments_and_foreign_sessions_have_no_reset_side_effects", malformed_arguments_and_foreign_sessions_have_no_reset_side_effects},
    {"unsupported_capabilities_reject_without_cleanup_or_clear", unsupported_capabilities_reject_without_cleanup_or_clear},
    {"validate_before_output_cleanup_and_reset_before_firmware_selection", validate_before_output_cleanup_and_reset_before_firmware_selection},
    {"keep_wifi_restore_works_during_maintenance_without_recovery_boot", keep_wifi_restore_works_during_maintenance_without_recovery_boot},
    {"reset_pending_freezes_program_wifi_and_mutations_until_restart", reset_pending_freezes_program_wifi_and_mutations_until_restart},
    {"cleared_storage_cold_boot_has_no_program_pages_or_servo_mapping", cleared_storage_cold_boot_has_no_program_pages_or_servo_mapping},
    {"invalid_original_image_keeps_program_and_storage_untouched", invalid_original_image_keeps_program_and_storage_untouched},
    {"output_or_wifi_cleanup_failure_never_clears_or_schedules", output_or_wifi_cleanup_failure_never_clears_or_schedules},
    {"partial_storage_failure_enters_fault_and_never_rewrites_old_ram", partial_storage_failure_enters_fault_and_never_rewrites_old_ram},
    {"boot_selection_failure_reports_failure_without_scheduled_restart", boot_selection_failure_reports_failure_without_scheduled_restart},
  };
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cout << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " restore-core groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
