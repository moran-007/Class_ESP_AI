#include "device_core.h"
#include "fake_hardware.h"

#include <functional>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
void require(bool condition, const std::string& message) {
  if (!condition) throw std::runtime_error(message);
}

std::string json(JsonVariantConst value) {
  std::string result;
  serializeJson(value, result);
  return result;
}

struct Draw {
  std::string op, text;
  int x = 0, y = 0, width = 0, height = 0;
};

class DisplayHardware : public FakeHardware {
 public:
  std::vector<Draw> draws;
  size_t display_begins = 0;
  bool display_release_ok = true;

  bool beginDisplay(const ai_maker::DisplaySpec& spec) override {
    ++display_begins;
    return FakeHardware::beginDisplay(spec);
  }
  bool fillDisplay(uint16_t color) override {
    draws.push_back({"fill", "", 0, 0, 0, 0});
    return FakeHardware::fillDisplay(color);
  }
  bool textDisplay(int x, int y, const std::string& value, uint16_t color) override {
    draws.push_back({"text", value, x, y, 0, 0});
    return FakeHardware::textDisplay(x, y, value, color);
  }
  bool rectDisplay(int x, int y, int width, int height, uint16_t color, bool filled) override {
    draws.push_back({"rect", "", x, y, width, height});
    return FakeHardware::rectDisplay(x, y, width, height, color, filled);
  }
  bool lineDisplay(int x1, int y1, int x2, int y2, uint16_t color) override {
    draws.push_back({"line", "", x1, y1, x2, y2});
    return FakeHardware::lineDisplay(x1, y1, x2, y2, color);
  }
  bool releaseDisplay() override {
    if (!display_release_ok) return false;
    return FakeHardware::releaseDisplay();
  }
  bool hasText(const std::string& value) const {
    for (const auto& draw : draws) if (draw.op == "text" && draw.text == value) return true;
    return false;
  }
  std::string lastTextAt(int x, int y) const {
    for (auto it = draws.rbegin(); it != draws.rend(); ++it)
      if (it->op == "text" && it->x == x && it->y == y) return it->text;
    return "";
  }
  size_t count(const std::string& op) const {
    size_t result = 0;
    for (const auto& draw : draws) if (draw.op == op) ++result;
    return result;
  }
};

JsonObject action(JsonArray steps, const char* op) {
  auto step = steps.add<JsonObject>();
  step["op"] = op;
  return step["args"].to<JsonObject>();
}

JsonDocument program() {
  JsonDocument result, config;
  deserializeJson(config, R"({"schema_version":1,"servos":[],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}})");
  result["schema_version"] = 2;
  result["config"].set(config.as<JsonVariantConst>());
  result["variables"].to<JsonArray>();
  result["pages"].to<JsonArray>();
  result["steps"].to<JsonArray>();
  return result;
}

void variable(JsonDocument& model, const char* name, int64_t start = 0,
              int32_t step = 1, uint32_t interval = 1000) {
  auto item = model["variables"].as<JsonArray>().add<JsonObject>();
  item["name"] = name;
  item["start"] = start;
  item["step"] = step;
  item["interval_ms"] = interval;
}

JsonArray page(JsonDocument& model, const char* id) {
  auto item = model["pages"].as<JsonArray>().add<JsonObject>();
  item["id"] = id;
  auto steps = item["steps"].to<JsonArray>();
  action(steps, "display.fill")["color"] = 0;
  auto text = action(steps, "display.text");
  text["text"] = id;
  text["x"] = 8;
  text["y"] = 8;
  text["color"] = 65535;
  return steps;
}

void field(JsonArray steps, const char* name, int y = 32, int width = 140) {
  auto args = action(steps, "display.value");
  args["name"] = name;
  args["x"] = 8;
  args["y"] = y;
  args["width"] = width;
  args["height"] = 16;
  args["color"] = 65535;
  args["background"] = 0;
}

void show(JsonArray steps, const char* id) { action(steps, "pages.show")["id"] = id; }
void wait(JsonArray steps, uint32_t ms) { action(steps, "wait")["ms"] = ms; }
void set(JsonArray steps, const char* name, int64_t value) {
  auto args = action(steps, "variable.set");
  args["name"] = name;
  args["value"] = value;
}
void add(JsonArray steps, const char* name, int32_t delta) {
  auto args = action(steps, "variable.add");
  args["name"] = name;
  args["delta"] = delta;
}
JsonObject condition(JsonArray steps, const char* name, const char* op, int64_t value) {
  auto step = steps.add<JsonObject>();
  step["op"] = "if.variable";
  auto args = step["args"].to<JsonObject>();
  args["name"] = name;
  args["operator"] = op;
  args["value"] = value;
  return step;
}

class Link {
 public:
  ai_maker::DeviceCore core;
  uint32_t now = 100;
  explicit Link(DisplayHardware& hardware, bool open = true) : core(hardware) {
    core.begin();
    if (open) ok("session.open");
  }
  JsonDocument call(const std::string& op, const std::string& args = "{}",
                    const std::string& session = "pages-program-tests") {
    JsonDocument request, parsed, response;
    require(!deserializeJson(parsed, args, DeserializationOption::NestingLimit(24)), "valid test arguments");
    request["kind"] = "request";
    request["protocol_version"] = 1;
    request["request_id"] = "program-pages";
    request["session_id"] = session;
    request["op"] = op;
    request["args"].set(parsed.as<JsonVariantConst>());
    require(!deserializeJson(response, core.process(json(request.as<JsonVariantConst>()), now)), "valid reply");
    return response;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto response = call(op, args);
    require(response["ok"].as<bool>(), op + ": " + response["code"].as<std::string>() +
            " " + response["message"].as<std::string>());
    return response;
  }
  void error(const std::string& op, const std::string& args, const char* code,
             const std::string& session = "pages-program-tests") {
    auto response = call(op, args, session);
    require(!response["ok"].as<bool>() && response["code"] == code,
            op + " must fail with " + code);
  }
  void save(const JsonDocument& model, bool loop = false, bool autostart = true) {
    ok("maintenance.enter");
    ok("program.save", "{\"program\":" + json(model.as<JsonVariantConst>()) +
       ",\"loop\":" + (loop ? "true" : "false") +
       ",\"autostart\":" + (autostart ? "true" : "false") + "}");
    ok("maintenance.exit");
  }
  void tick(uint32_t at) { now = at; core.tick(at); }
  JsonDocument info() { return ok("program.info"); }
  int64_t value(const char* name) {
    auto reply = info();
    require(reply["data"]["variables"][name].is<int64_t>(), std::string("variable exists: ") + name);
    return reply["data"]["variables"][name].as<int64_t>();
  }
};

void autonomous_hidden_variables_latest_page_and_no_nvs_writes() {
  auto model = program();
  variable(model, "count");
  variable(model, "other", 10, 2, 500);
  auto first = page(model, "page1");
  field(first, "count");
  field(first, "other", 64);
  page(model, "page2");
  field(page(model, "page3"), "count");
  auto steps = model["steps"].as<JsonArray>();
  show(steps, "page2"); wait(steps, 5000);
  show(steps, "page1"); wait(steps, 1000);
  show(steps, "page3"); wait(steps, 1000);
  show(steps, "page1");

  DisplayHardware hardware;
  Link writer(hardware);
  writer.save(model);
  require(hardware.draws.empty(), "saving a page program never draws");
  auto downloaded = writer.ok("program.download");
  require(json(downloaded["data"]["program"]) == json(model.as<JsonVariantConst>()), "complete model roundtrip");
  writer.ok("session.close");
  const auto saves = hardware.saves, program_saves = hardware.program_saves;
  const auto persisted = hardware.program_state;
  Link boot(hardware, false);
  // No process()/USB requests occur between these ticks: timers run without a host.
  boot.tick(100);
  require(hardware.hasText("page2") && hardware.display_begins == 1, "show initializes display without display.begin");
  hardware.draws.clear();
  boot.tick(1099); boot.tick(3100); boot.tick(5099);
  require(hardware.draws.empty(), "hidden bound variables do not draw during a long wait");
  require(boot.value("count") == 4 && boot.value("other") == 28, "all hidden timers advance and catch up");
  boot.tick(5100);
  require(hardware.lastTextAt(8, 32) == "5" && hardware.lastTextAt(8, 64) == "30", "first visible frame uses current variables");
  require(!hardware.draws.empty() && hardware.draws.front().op == "fill", "a new page clears first");
  hardware.draws.clear();
  boot.tick(6100);
  require(hardware.hasText("page3") && hardware.lastTextAt(8, 32) == "6", "third page shares the same variable epoch");
  hardware.draws.clear();
  boot.tick(7100);
  require(hardware.hasText("page1") && hardware.lastTextAt(8, 32) == "7", "returning to first page does not reset variable");
  auto info = boot.info();
  require(info["data"]["schema_version"] == 2 && info["data"]["page"] == "page1" &&
          info["data"]["running"].as<bool>(), "finite schema2 main keeps the page and background running");
  require(hardware.saves == saves && hardware.program_saves == program_saves &&
          hardware.program_state == persisted, "timers and page switches never rewrite NVS");
}

void visible_fields_only_redraw_changes_and_coalesce_elapsed_ticks() {
  auto model = program();
  variable(model, "fast");
  variable(model, "slow", 10, 1, 2000);
  auto first = page(model, "page1");
  field(first, "fast"); field(first, "slow", 64);
  show(model["steps"].as<JsonArray>(), "page1");
  DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100);
  hardware.draws.clear();
  boot.tick(1099);
  require(hardware.draws.empty(), "unchanged visible fields do not draw");
  boot.tick(1100);
  require(hardware.count("rect") == 1 && hardware.count("text") == 1 && hardware.draws.size() == 2,
          "one changed field gets exactly one local erase and text draw");
  require(hardware.draws[0].op == "rect" && hardware.draws[0].x == 8 && hardware.draws[0].y == 32 &&
          hardware.draws[0].width == 140 && hardware.draws[0].height == 16 &&
          hardware.lastTextAt(8, 32) == "1", "local redraw uses only the changed binding rectangle");
  hardware.draws.clear();
  boot.tick(6100);
  require(hardware.draws.size() == 4 && hardware.count("rect") == 2 && hardware.count("text") == 2,
          "missed periods coalesce to one draw per changed field");
  require(hardware.lastTextAt(8, 32) == "6" && hardware.lastTextAt(8, 64) == "13" &&
          !hardware.hasText("page1") && hardware.count("fill") == 0,
          "catch-up preserves static page content");
  hardware.draws.clear(); boot.tick(6100); boot.info();
  require(hardware.draws.empty(), "same timestamp and status query do not redraw stable fields");
}

void same_page_show_manual_commands_and_variable_branches() {
  auto model = program(); variable(model, "manual", 7, 0, 0);
  field(page(model, "page1"), "manual"); page(model, "page2");
  auto steps = model["steps"].as<JsonArray>();
  show(steps, "page1"); wait(steps, 100);
  show(steps, "page1"); set(steps, "manual", 7); wait(steps, 100);
  add(steps, "manual", 2);
  auto first = condition(steps, "manual", ">=", 9);
  set(first["then"].to<JsonArray>(), "manual", -4);
  set(first["else"].to<JsonArray>(), "manual", 99);
  wait(steps, 100);
  auto second = condition(steps, "manual", "<", 0);
  show(second["then"].to<JsonArray>(), "page2");
  show(second["else"].to<JsonArray>(), "page1");
  wait(steps, 100);
  set(steps, "manual", 12);
  auto third = condition(steps, "manual", "==", 0);
  set(third["then"].to<JsonArray>(), "manual", 99);
  add(third["else"].to<JsonArray>(), "manual", -2);
  show(steps, "page1");
  DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100); hardware.draws.clear();
  boot.tick(200);
  require(hardware.draws.empty() && boot.value("manual") == 7, "same-page show and same-value set do not redraw");
  boot.tick(300);
  require(boot.value("manual") == -4 && hardware.lastTextAt(8, 32) == "-4" && !hardware.hasText("9"),
          "manual add and true branch publish only final value per tick");
  hardware.draws.clear(); boot.tick(400);
  require(hardware.hasText("page2"), "signed variable comparison selects the page");
  hardware.draws.clear(); boot.tick(500);
  require(boot.value("manual") == 10 && hardware.lastTextAt(8, 32) == "10", "false branch and negative delta retain exact value across pages");
}

void root_loop_preserves_variable_epoch_and_skips_repeated_display_begin() {
  auto model = program(); variable(model, "count"); variable(model, "loops", 0, 0, 0);
  field(page(model, "page1"), "count");
  auto steps = model["steps"].as<JsonArray>();
  action(steps, "display.begin"); show(steps, "page1"); add(steps, "loops", 1); wait(steps, 100);
  DisplayHardware hardware; Link writer(hardware); writer.save(model, true); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100); hardware.draws.clear();
  boot.tick(200); boot.tick(201);
  require(hardware.display_begins == 1 && hardware.draws.empty(), "schema2 loop does not reinitialize display or redraw unchanged page");
  boot.tick(1100); boot.tick(1101); boot.tick(2100);
  require(boot.value("count") == 2 && boot.value("loops") >= 2, "root repeats main without resetting timed or manual variables");
  require(hardware.display_begins == 1 && hardware.count("fill") == 0, "root loop never flashes the whole screen");
}

void same_tick_page_switches_render_only_the_final_page() {
  auto model = program(); variable(model, "manual", 0, 0, 0);
  field(page(model, "page1"), "manual"); field(page(model, "page2"), "manual");
  auto steps = model["steps"].as<JsonArray>();
  show(steps, "page1"); show(steps, "page2"); set(steps, "manual", 5);
  DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100);
  require(!hardware.hasText("page1") && hardware.hasText("page2") &&
          hardware.lastTextAt(8, 32) == "5" && !hardware.hasText("0"),
          "intermediate pages and values are not sent to SPI");
}

void timers_advance_before_conditions_and_manual_set_keeps_epoch() {
  auto model = program(); variable(model, "count"); variable(model, "other", 0, 2, 1000);
  auto first = page(model, "page1"); field(first, "count"); field(first, "count", 64);
  field(page(model, "page2"), "other"); page(model, "page3");
  auto steps = model["steps"].as<JsonArray>();
  show(steps, "page3"); wait(steps, 1000);
  auto outer = condition(steps, "count", "==", 1);
  auto inner = condition(outer["then"].to<JsonArray>(), "other", "==", 2);
  show(inner["then"].to<JsonArray>(), "page1");
  show(inner["else"].to<JsonArray>(), "page2");
  show(outer["else"].to<JsonArray>(), "page3");
  wait(steps, 500); set(steps, "count", 10); wait(steps, 500);
  DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100); hardware.draws.clear(); boot.tick(1100);
  require(boot.info()["data"]["page"] == "page1" && hardware.lastTextAt(8, 32) == "1" &&
          hardware.lastTextAt(8, 64) == "1", "all timers advance before conditions and every binding shares one snapshot");
  hardware.draws.clear(); boot.tick(1600);
  require(boot.value("count") == 10 && hardware.lastTextAt(8, 32) == "10" &&
          hardware.lastTextAt(8, 64) == "10", "manual set updates every visible binding");
  boot.tick(2100);
  require(boot.value("count") == 11, "manual set does not postpone the timer's original deadline");
}

void short_fields_use_hashes_without_truncating_the_variable() {
  auto model = program(); variable(model, "manual", 123, 0, 0);
  field(page(model, "page1"), "manual", 32, 14);
  auto steps = model["steps"].as<JsonArray>();
  show(steps, "page1"); wait(steps, 100); set(steps, "manual", -1); wait(steps, 100);
  set(steps, "manual", -1234); wait(steps, 100); set(steps, "manual", 7);
  DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100);
  require(hardware.lastTextAt(8, 32) == "##" && boot.value("manual") == 123, "positive overflow is a display marker only");
  boot.tick(200); require(hardware.lastTextAt(8, 32) == "-1", "negative sign participates in width budget");
  boot.tick(300); require(hardware.lastTextAt(8, 32) == "##" && boot.value("manual") == -1234, "negative overflow preserves exact signed value");
  hardware.draws.clear(); boot.tick(400);
  require(hardware.draws.size() == 2 && hardware.draws.front().width == 14 &&
          hardware.lastTextAt(8, 32) == "7", "a shorter value clears old hashes within its field");
}

void timer_wraparound_and_signed_boundaries() {
  {
    auto model = program(); variable(model, "count", 3, -2, 1000); field(page(model, "page1"), "count");
    show(model["steps"].as<JsonArray>(), "page1");
    DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
    Link boot(hardware, false); const uint32_t epoch = 0xffffff00u;
    boot.tick(epoch); boot.tick(epoch + 999u); require(boot.value("count") == 3, "no early update across millis wrap");
    boot.tick(epoch + 1000u); require(boot.value("count") == 1, "timer deadline survives millis wrap");
    boot.tick(epoch + 5000u); require(boot.value("count") == -7, "negative step catch-up survives millis wrap");
  }
  for (bool negative : {false, true}) {
    const auto boundary = negative ? std::numeric_limits<int64_t>::min() : std::numeric_limits<int64_t>::max();
    const auto initial = negative ? boundary + 1 : boundary - 1;
    auto model = program(); variable(model, "count", initial, negative ? -1 : 1, 1000);
    field(page(model, "page1"), "count"); show(model["steps"].as<JsonArray>(), "page1");
    DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
    const auto saved = hardware.program_state;
    Link boot(hardware, false); boot.tick(100); boot.tick(1100);
    require(boot.value("count") == boundary, "exact signed boundary is representable");
    boot.tick(2100); auto info = boot.info();
    require(!info["data"]["running"].as<bool>() && info["data"]["error"] != "" &&
            info["data"]["variables"]["count"].as<int64_t>() == boundary, "timer overflow stops before modifying signed value");
    require(hardware.program_state == saved, "timer overflow never persists runtime state");
  }
}

void manual_and_catchup_overflow_are_checked_before_arithmetic() {
  for (bool negative : {false, true}) {
    const auto boundary = negative ? std::numeric_limits<int64_t>::min() : std::numeric_limits<int64_t>::max();
    auto model = program(); variable(model, "manual", boundary, 0, 0);
    field(page(model, "page1"), "manual"); auto steps = model["steps"].as<JsonArray>();
    show(steps, "page1"); wait(steps, 100); add(steps, "manual", negative ? -1 : 1);
    DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
    Link boot(hardware, false); boot.tick(100); boot.tick(200); auto info = boot.info();
    require(!info["data"]["running"].as<bool>() && info["data"]["error"] != "" &&
            info["data"]["variables"]["manual"].as<int64_t>() == boundary, "manual add cannot wrap signed64");

    auto skipped = program();
    variable(skipped, "count", negative ? boundary + 10 : boundary - 10,
             negative ? std::numeric_limits<int32_t>::min() : std::numeric_limits<int32_t>::max(), 50);
    field(page(skipped, "page1"), "count"); show(skipped["steps"].as<JsonArray>(), "page1");
    DisplayHardware delayed; Link uploader(delayed); uploader.save(skipped); uploader.ok("session.close");
    Link after_gap(delayed, false); after_gap.tick(100); after_gap.tick(1000100); auto failed = after_gap.info();
    require(!failed["data"]["running"].as<bool>() && failed["data"]["error"] != "", "large catch-up checks multiplication and addition before overflow");
  }
}

void stop_restart_and_clear_reset_only_at_explicit_boundaries() {
  auto model = program(); variable(model, "count"); field(page(model, "page1"), "count");
  show(model["steps"].as<JsonArray>(), "page1");
  DisplayHardware hardware; Link live(hardware); live.save(model, false, false);
  live.ok("program.start"); live.tick(100); live.tick(1100); require(live.value("count") == 1, "explicit execution starts timers immediately");
  live.ok("program.stop"); const auto stopped = live.value("count"); hardware.draws.clear();
  live.tick(5100); require(live.value("count") == stopped && hardware.draws.empty(), "stopped variables and screen remain idle");
  live.ok("program.start"); live.tick(5100);
  require(live.value("count") == 0 && hardware.lastTextAt(8, 32) == "0", "explicit restart resets value and timer epoch");
  live.ok("maintenance.enter"); live.ok("program.clear"); auto cleared = live.info();
  require(!cleared["data"]["saved"].as<bool>() && cleared["data"]["page"] == "" &&
          cleared["data"]["variables"].as<JsonObjectConst>().size() == 0, "clear removes page and variable context");
}

void autonomous_takeover_single_owner_and_cold_restart() {
  auto model = program(); variable(model, "count"); field(page(model, "page1"), "count");
  show(model["steps"].as<JsonArray>(), "page1");
  DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
  Link boot(hardware, false); boot.tick(100); boot.tick(1100);
  require(!boot.ok("device.status")["data"]["session_active"].as<bool>() && boot.value("count") == 1,
          "read-only diagnostics leave autonomous program running");
  boot.ok("session.open"); require(!boot.info()["data"]["running"].as<bool>() && !hardware.display_active, "first session stops background program and releases display");
  boot.error("session.open", "{}", "DEVICE_BUSY", "another-owner");
  const auto value = boot.value("count"); hardware.draws.clear(); boot.tick(2100);
  require(boot.value("count") == value && hardware.draws.empty(), "takeover freezes all timers");
  boot.ok("session.close"); boot.tick(3100);
  require(!boot.info()["data"]["running"].as<bool>(), "closing owner never implicitly restores saved program");
  Link reboot(hardware, false); reboot.tick(100);
  require(reboot.value("count") == 0 && reboot.info()["data"]["running"].as<bool>(), "cold boot starts from saved initial value");
}

void explicit_close_expiry_and_maintenance_stop_background_tasks() {
  for (bool expiry : {false, true}) {
    auto model = program(); variable(model, "count"); field(page(model, "page1"), "count");
    show(model["steps"].as<JsonArray>(), "page1");
    DisplayHardware hardware; Link live(hardware); live.save(model); live.ok("program.start"); live.tick(100); live.tick(1100);
    if (expiry) live.tick(6100);
    else live.ok("session.close");
    auto info = live.info();
    require(!info["data"]["running"].as<bool>(), "session close or lease expiry stops schema2 background work");
    const auto value = live.value("count"); hardware.draws.clear(); live.tick(12100);
    require(live.value("count") == value && hardware.draws.empty(), "no timer activity after ownership ends");
  }
  auto model = program(); variable(model, "count"); field(page(model, "page1"), "count");
  show(model["steps"].as<JsonArray>(), "page1");
  DisplayHardware hardware; Link live(hardware); live.save(model); live.ok("maintenance.enter"); live.ok("session.close");
  hardware.draws.clear(); Link maintained(hardware, false); maintained.tick(100); maintained.tick(5100);
  require(!maintained.info()["data"]["running"].as<bool>() && hardware.draws.empty(), "persisted maintenance prevents schema2 boot");
}

void draw_failure_and_failed_takeover_cleanup_preserve_saved_model() {
  auto model = program(); variable(model, "count"); field(page(model, "page1"), "count");
  show(model["steps"].as<JsonArray>(), "page1");
  {
    DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
    Link boot(hardware, false); boot.tick(100); const auto saved = hardware.program_state;
    hardware.output_ok = false; boot.tick(1100); auto info = boot.info();
    require(!info["data"]["running"].as<bool>() && info["data"]["error"] != "", "visible-field hardware failure is reported and stops execution");
    require(hardware.program_state == saved, "failed draw never changes persisted model");
  }
  {
    DisplayHardware hardware; Link writer(hardware); writer.save(model); writer.ok("session.close");
    Link boot(hardware, false); boot.tick(100); hardware.display_release_ok = false;
    boot.error("session.open", "{}", "HARDWARE_ERROR");
    require(boot.info()["data"]["cleanup_required"].as<bool>(), "failed takeover cleanup retains output ownership");
    boot.error("session.open", "{}", "HARDWARE_ERROR", "another-owner");
    hardware.display_release_ok = true; boot.ok("session.open");
    require(!boot.info()["data"]["cleanup_required"].as<bool>(), "successful cleanup retry permits a new session");
  }
}

void failed_save_disable_clear_and_corrupt_record_keep_boot_policy() {
  auto model = program(); variable(model, "count"); field(page(model, "page1"), "count");
  show(model["steps"].as<JsonArray>(), "page1");
  DisplayHardware hardware; Link live(hardware); live.save(model); const auto saved = hardware.program_state;
  hardware.program_save_ok = false; live.ok("maintenance.enter");
  model["variables"][0]["start"] = 9;
  live.error("program.save", "{\"program\":" + json(model.as<JsonVariantConst>()) +
             ",\"loop\":false,\"autostart\":true}", "STORAGE_ERROR");
  require(hardware.program_state == saved, "failed schema2 replacement retains complete old record");
  hardware.program_save_ok = true; live.ok("program.disable"); live.ok("maintenance.exit"); live.ok("session.close");
  Link disabled(hardware, false); disabled.tick(100);
  require(!disabled.info()["data"]["enabled"].as<bool>() && !disabled.info()["data"]["running"].as<bool>(), "disabled schema2 remains stopped after reboot");
  disabled.ok("session.open"); disabled.ok("maintenance.enter"); disabled.ok("program.enable");
  disabled.ok("maintenance.exit"); disabled.ok("session.close");
  hardware.program_state += " trailing";
  Link corrupt(hardware, false); corrupt.tick(100); auto info = corrupt.info();
  require(!info["data"]["running"].as<bool>() && info["data"]["error"] != "", "corrupt schema2 record never autostarts");
  corrupt.ok("session.open"); corrupt.ok("maintenance.enter"); corrupt.ok("program.clear");
  corrupt.ok("maintenance.exit"); corrupt.ok("session.close");
  Link cleared(hardware, false); cleared.tick(100);
  require(!cleared.info()["data"]["saved"].as<bool>() && !cleared.info()["data"]["running"].as<bool>(), "clear persists across reboot");
}
}  // namespace

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
    {"autonomous_hidden_variables_latest_page_and_no_nvs_writes", autonomous_hidden_variables_latest_page_and_no_nvs_writes},
    {"visible_fields_only_redraw_changes_and_coalesce_elapsed_ticks", visible_fields_only_redraw_changes_and_coalesce_elapsed_ticks},
    {"same_page_show_manual_commands_and_variable_branches", same_page_show_manual_commands_and_variable_branches},
    {"root_loop_preserves_variable_epoch_and_skips_repeated_display_begin", root_loop_preserves_variable_epoch_and_skips_repeated_display_begin},
    {"same_tick_page_switches_render_only_the_final_page", same_tick_page_switches_render_only_the_final_page},
    {"timers_advance_before_conditions_and_manual_set_keeps_epoch", timers_advance_before_conditions_and_manual_set_keeps_epoch},
    {"short_fields_use_hashes_without_truncating_the_variable", short_fields_use_hashes_without_truncating_the_variable},
    {"timer_wraparound_and_signed_boundaries", timer_wraparound_and_signed_boundaries},
    {"manual_and_catchup_overflow_are_checked_before_arithmetic", manual_and_catchup_overflow_are_checked_before_arithmetic},
    {"stop_restart_and_clear_reset_only_at_explicit_boundaries", stop_restart_and_clear_reset_only_at_explicit_boundaries},
    {"autonomous_takeover_single_owner_and_cold_restart", autonomous_takeover_single_owner_and_cold_restart},
    {"explicit_close_expiry_and_maintenance_stop_background_tasks", explicit_close_expiry_and_maintenance_stop_background_tasks},
    {"draw_failure_and_failed_takeover_cleanup_preserve_saved_model", draw_failure_and_failed_takeover_cleanup_preserve_saved_model},
    {"failed_save_disable_clear_and_corrupt_record_keep_boot_policy", failed_save_disable_clear_and_corrupt_record_keep_boot_policy},
  };
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cout << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " program-page runtime groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
