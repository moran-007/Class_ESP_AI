#include "device_core.h"
#include "fake_hardware.h"
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
void require(bool value, const std::string& message) { if (!value) throw std::runtime_error(message); }
std::string json(JsonVariantConst value) { std::string out; serializeJson(value, out); return out; }
const std::string audio = R"({"bclk":42,"ws":41,"din":21,"dout":40,"sd":39,"mic_channel":"left","volume":20})";
const std::string model = R"({"schema_version":2,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}},"variables":[{"name":"elapsed","start":0,"step":1,"interval_ms":1000}],"pages":[{"id":"home","steps":[{"op":"display.fill","args":{"color":0}},{"op":"display.text","args":{"x":0,"y":0,"text":"original","color":65535}},{"op":"display.value","args":{"name":"elapsed","x":0,"y":32,"width":140,"height":16,"color":65535,"background":0}}]},{"id":"busy","steps":[{"op":"display.text","args":{"x":0,"y":0,"text":"waiting","color":65535}}]}],"steps":[{"op":"pages.show","args":{"id":"home"}}]})";
struct Display : FakeHardware {
  std::vector<std::string> texts;
  ai_maker::ClockSnapshot clock;
  ai_maker::ClockSnapshot clockStatus() const override { return clock; }
  bool display_release_ok = true;
  bool textDisplay(int x, int y, const std::string& text, uint16_t color) override {
    texts.push_back(text); return FakeHardware::textDisplay(x, y, text, color);
  }
  bool releaseDisplay() override { return display_release_ok && FakeHardware::releaseDisplay(); }
  bool has(const std::string& text) const { for (const auto& value : texts) if (value == text) return true; return false; }
};
struct Link {
  Display& hw;
  ai_maker::DeviceCore core;
  uint32_t now = 100;
  explicit Link(Display& hardware, bool open = true) : hw(hardware), core(hw) { core.begin(); if (open) ok("session.open"); }
  JsonDocument call(const std::string& op, const std::string& args = "{}", const std::string& owner = "interactive") {
    JsonDocument request, body, response;
    require(!deserializeJson(body, args), "test args parse");
    request["kind"] = "request"; request["protocol_version"] = 1; request["request_id"] = "interactive";
    request["session_id"] = owner; request["op"] = op;
    std::string wire = json(request.as<JsonVariantConst>());
    wire.pop_back(); wire += ",\"args\":" + args + "}";  // Preserve raw1.0 versus1 on the wire.
    require(!deserializeJson(response, core.process(wire, now)), "test response parses");
    return response;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto reply = call(op, args);
    require(reply["ok"].as<bool>(), op + " => " + reply["code"].as<std::string>() + " " + reply["message"].as<std::string>());
    return reply;
  }
  void error(const std::string& op, const std::string& args = "{}", const std::string& code = "") {
    auto reply = call(op, args); require(!reply["ok"].as<bool>(), op + " unexpectedly accepted: " + args);
    if (!code.empty()) require(reply["code"] == code, op + " wrong error " + reply["code"].as<std::string>());
  }
  void prepare(const std::string& program = model) {
    ok("maintenance.enter");
    ok("program.save", "{\"program\":" + program + ",\"loop\":false,\"autostart\":false}");
    ok("audio.configure", audio); ok("maintenance.exit"); ok("audio.begin");
  }
  void tick(uint32_t at) { now = at; core.tick(at); }
  JsonDocument info() { return ok("program.info"); }
  int64_t elapsed() { return info()["data"]["variables"]["elapsed"].as<int64_t>(); }
};
void default_start_remains_exclusive_and_interactive_requires_schema2() {
  Display hw; Link link(hw); link.prepare(); link.ok("program.start");
  require(!link.info()["data"]["interactive"].as<bool>() && !link.ok("audio.info")["data"]["configured"].as<bool>(), "default start clears live audio mapping");
  link.error("audio.begin", "{}", "RESOURCE_CONFLICT");
  link.error("program.page.show", R"({"id":"home"})", "RESOURCE_CONFLICT");
  link.ok("program.stop"); link.ok("maintenance.enter");
  link.ok("program.save", R"({"program":{"schema_version":1,"config":{"schema_version":1,"servos":[]},"steps":[{"op":"wait","args":{"ms":1000}}]},"loop":false,"autostart":false})");
  link.ok("maintenance.exit"); link.error("program.start", R"({"interactive":true})", "PROGRAM_INVALID");
  for (const auto* args : {R"({"interactive":1})", R"({"interactive":true,"extra":1})"}) link.error("program.start", args, "INVALID_ARGUMENT");
}
void audio_and_runtime_pages_share_one_counter_without_persisting() {
  Display hw; Link link(hw); link.prepare(); const auto saved = hw.program_state;
  link.ok("program.start", R"({"interactive":true})"); link.tick(100);
  require(link.info()["data"]["interactive"].as<bool>() && hw.audio_active && hw.audio_begins == 2, "interactive starts a fresh driver with the retained map");
  link.ok("audio.record.begin"); link.ok("audio.read", R"({"bytes":768})");
  link.ok("program.page.show", R"({"id":"busy"})");
  link.ok("program.page.text", R"({"page_id":"home","index":1,"text":"AI reply"})");
  link.tick(1100); require(link.elapsed() == 1 && !hw.has("AI reply"), "hidden text and elapsed advance without drawing hidden page");
  link.ok("audio.record.end"); link.ok("audio.play.begin");
  link.ok("audio.write", R"({"offset":0,"data":"AAABAA=="})");
  link.tick(2100); require(link.elapsed() == 2, "playback does not stop the board counter");
  link.ok("audio.play.end"); link.ok("program.page.show", R"({"id":"home"})"); link.tick(2101);
  require(hw.has("AI reply") && hw.has("2"), "returning page uses latest device variable and retained text");
  require(hw.program_state == saved && hw.program_saves == 1, "online text and page changes never save or restart model");
  link.ok("audio.release"); require(!hw.audio_active, "explicit audio release is permitted"); link.ok("audio.begin");
  for (const auto& item : std::vector<std::pair<std::string, std::string>>{
      {"audio.configure", audio}, {"audio.unconfigure", "{}"}, {"display.fill", R"({"color":0})"},
      {"pages.show", R"({"id":"home"})"}, {"gpio.setup", R"({"pin":12,"mode":"output"})"}})
    link.error(item.first, item.second, "RESOURCE_CONFLICT");
}
void runtime_text_validation_and_cross_page_lifecycle() {
  Display hw; Link link(hw); link.prepare(); link.ok("program.start", R"({"interactive":true})"); link.tick(100);
  for (const auto* args : {R"({"page_id":"missing","index":1,"text":"x"})", R"({"page_id":"home","index":0,"text":"x"})",
      R"({"page_id":"home","index":2,"text":"x"})", R"({"page_id":"home","index":true,"text":"x"})",
      R"({"page_id":"home","index":1.0,"text":"x"})", R"({"page_id":"home","index":1,"text":""})",
      R"({"page_id":"home","index":1,"text":"bad\u0000tail"})", R"({"page_id":"home","index":1,"text":"x","extra":1})"})
    link.error("program.page.text", args, "INVALID_ARGUMENT");
  link.error("program.page.show", R"({"id":"missing"})", "INVALID_ARGUMENT");
  link.ok("program.page.text", R"({"page_id":"home","index":1,"text":"new"})"); link.tick(101);
  const auto writes = hw.display_writes;
  link.ok("program.page.text", R"({"page_id":"home","index":1,"text":"new"})"); link.tick(102);
  require(hw.display_writes == writes, "setting unchanged text does not repaint");
  link.ok("program.page.show", R"({"id":"busy"})"); link.tick(103);
  link.ok("program.page.show", R"({"id":"home"})"); link.tick(104); require(hw.has("new"), "override survives page switches");
  link.ok("program.stop"); hw.texts.clear(); link.ok("program.start", R"({"interactive":true})"); link.tick(105);
  require(hw.has("original") && !hw.has("new"), "restart clears runtime overrides");
}
void audio_conflicting_program_mapping_is_rejected_before_driver_start() {
  for (bool servo : {false, true}) {
    JsonDocument program; require(!deserializeJson(program, model), "model parses");
    if (servo) {
      auto s = program["config"]["servos"].as<JsonArray>().add<JsonObject>();
      s["name"] = "arm"; s["pin"] = 40; s["min_angle"] = 30; s["max_angle"] = 150;
      s["min_pulse_us"] = 1000; s["max_pulse_us"] = 2000;
    } else program["config"]["display"]["mosi"] = 21;
    Display hw; Link link(hw); link.prepare(json(program.as<JsonVariantConst>())); const auto starts = hw.audio_begins;
    link.error("program.start", R"({"interactive":true})", "HARDWARE_ERROR");
    require(hw.audio_begins == starts && !link.info()["data"]["running"].as<bool>(), "conflict cannot initialize new audio or run program");
  }
}
void stop_close_expiry_maintenance_and_failures_remove_interactivity() {
  for (int way = 0; way < 5; ++way) {
    Display hw; Link link(hw); link.prepare(); link.ok("program.start", R"({"interactive":true})"); link.tick(100);
    if (way == 0) link.ok("program.stop");
    if (way == 1) link.ok("session.close");
    if (way == 2) link.tick(6100);
    if (way == 3) link.ok("maintenance.enter");
    if (way == 4) { hw.output_ok = false; link.tick(1100); }
    auto info = link.info();
    require(!info["data"]["running"].as<bool>() && !info["data"]["interactive"].as<bool>(), "all stop paths clear interactive flag");
    if (way == 1 || way == 2) link.ok("session.open");
    link.error("program.page.show", R"({"id":"home"})");
  }
  Display hw; Link link(hw); link.prepare(); link.ok("program.start", R"({"interactive":true})"); link.tick(100);
  hw.audio_release_ok = false; link.error("program.stop", "{}", "HARDWARE_ERROR");
  require(link.info()["data"]["cleanup_required"].as<bool>(), "failed release retains ownership");
  link.error("program.page.show", R"({"id":"home"})", "RESOURCE_CONFLICT");
  link.error("audio.begin", "{}", "RESOURCE_CONFLICT");
}
void clock_fields_refresh_current_page_and_keep_hidden_variables_running() {
  Display hw; Link link(hw);
  JsonDocument project; require(!deserializeJson(project, model), "model parse");
  auto clock = project["pages"][0]["steps"].as<JsonArray>().add<JsonObject>();
  clock["op"] = "display.clock";
  auto args = clock["args"].to<JsonObject>();
  args["x"] = 0; args["y"] = 64; args["width"] = 140; args["height"] = 32;
  args["color"] = 65535; args["background"] = 0; args["format"] = "datetime";
  link.prepare(json(project.as<JsonVariantConst>()));
  link.ok("program.start", R"({"interactive":true})"); link.tick(100);
  require(hw.has("---- -- --\n--:--:--"), "unsynchronized clock renders explicit placeholder");
  hw.clock.valid = true; hw.clock.source = "ntp"; hw.clock.local = "2026-12-02T21:00:00";
  link.tick(1100); require(hw.has("2026-12-02\n21:00:00"), "clock becomes current board date/time");
  const auto writes = hw.display_writes;
  link.tick(1101); require(hw.display_writes == writes, "unchanged fields do not redraw");
  link.ok("program.page.show", R"({"id":"busy"})"); link.tick(1200);
  hw.texts.clear(); hw.clock.local = "2026-12-02T21:00:04"; link.tick(4100);
  require(!hw.has("2026-12-02\n21:00:04") && link.elapsed() == 4, "hidden clock never draws and board variable continues");
  link.ok("program.page.show", R"({"id":"home"})"); link.tick(4101);
  require(hw.has("2026-12-02\n21:00:04") && hw.has("4"), "returning page shows latest time and variable");
}
}  // namespace
int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
    {"clock_fields_refresh_current_page_and_keep_hidden_variables_running", clock_fields_refresh_current_page_and_keep_hidden_variables_running},
    {"default_start_remains_exclusive_and_interactive_requires_schema2", default_start_remains_exclusive_and_interactive_requires_schema2},
    {"audio_and_runtime_pages_share_one_counter_without_persisting", audio_and_runtime_pages_share_one_counter_without_persisting},
    {"runtime_text_validation_and_cross_page_lifecycle", runtime_text_validation_and_cross_page_lifecycle},
    {"audio_conflicting_program_mapping_is_rejected_before_driver_start", audio_conflicting_program_mapping_is_rejected_before_driver_start},
    {"stop_close_expiry_maintenance_and_failures_remove_interactivity", stop_close_expiry_maintenance_and_failures_remove_interactivity}};
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cout << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " interactive-program groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
