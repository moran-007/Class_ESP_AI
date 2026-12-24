// Exercises production DeviceCore with simulated electrical hardware only.
#include "device_core.h"
#include "fake_hardware.h"
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
void require(bool value, const std::string& why) {
  if (!value) throw std::runtime_error(why);
}
std::string json(JsonVariantConst value) {
  std::string result; serializeJson(value, result); return result;
}
std::string changed(const std::string& source, const char* key, int value) {
  JsonDocument item;
  require(!deserializeJson(item, source), "valid test mapping");
  item[key] = value; return json(item.as<JsonVariantConst>());
}
std::string persistence(const std::string& source, bool save) {
  JsonDocument item;
  require(!deserializeJson(item, source), "valid test mapping");
  item["persist"] = save; return json(item.as<JsonVariantConst>());
}
const std::string kDisplay = R"({"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60})";
const std::string kServo = R"({"name":"head","pin":14,"min_angle":30,"max_angle":150,"min_pulse_us":1000,"max_pulse_us":2000})";
const std::string kAudio = R"({"bclk":42,"ws":41,"din":21,"dout":40,"sd":39,"mic_channel":"left","volume":20})";
const std::string kSaved = R"({"schema_version":1,"servos":[{"name":"head","pin":14,"min_angle":30,"max_angle":150,"min_pulse_us":1000,"max_pulse_us":2000}],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}})";

class PinHardware final : public FakeHardware {
 public:
  bool display_release_ok = true;
  size_t display_releases = 0;
  bool releaseDisplay() override {
    ++display_releases;
    if (!display_release_ok) return false;
    return FakeHardware::releaseDisplay();
  }
};

struct Fixture {
  PinHardware hardware;
  ai_maker::DeviceCore core{hardware};
  std::string session = "first-program";
  uint32_t now = 100;
  unsigned sequence = 0;
  explicit Fixture(const std::string& stored = "") {
    hardware.state = stored; core.begin();
  }
  JsonDocument call(const std::string& op, const std::string& args = "{}") {
    JsonDocument request, parsed, reply;
    require(!deserializeJson(parsed, args, DeserializationOption::NestingLimit(24)), "valid request args");
    request["kind"] = "request"; request["protocol_version"] = 1;
    const std::string id = "pins-" + std::to_string(++sequence);
    request["request_id"] = id; request["session_id"] = session; request["op"] = op;
    request["args"].set(parsed.as<JsonVariantConst>());
    require(!deserializeJson(reply, core.process(json(request.as<JsonVariantConst>()), now)), "valid JSON reply");
    require(reply["request_id"] == id, "matched request ID"); return reply;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto reply = call(op, args);
    require(reply["ok"].as<bool>(), op + " failed: " + reply["code"].as<std::string>() + " " + reply["message"].as<std::string>());
    return reply;
  }
  JsonDocument error(const std::string& op, const std::string& args, const char* code) {
    auto reply = call(op, args);
    require(!reply["ok"].as<bool>() && reply["code"] == code,
            op + " expected " + code + ", got " + json(reply.as<JsonVariantConst>()));
    return reply;
  }
  void open() { ok("session.open"); }
  void save(const std::string& config = kSaved) {
    ok("maintenance.enter");
    JsonDocument args, parsed;
    require(!deserializeJson(parsed, config), "valid saved config");
    args["config"].set(parsed.as<JsonVariantConst>());
    args["expected_revision"] = ok("config.get")["data"]["revision"];
    ok("config.apply", json(args.as<JsonVariantConst>())); ok("maintenance.exit");
  }
  void nextProgram() {
    ok("session.close"); session += "-next"; open();
  }
  std::string owner(int pin) {
    const auto reply = ok("pins.list");
    for (JsonObjectConst item : reply["data"]["pins"].as<JsonArrayConst>())
      if (item["pin"] == pin) return item["owner"].as<std::string>();
    throw std::runtime_error("missing GPIO in pins.list");
  }
  std::string savedConfig() { return json(ok("config.get")["data"]["config"]); }
  std::string sessionConfig() { return json(ok("config.get")["data"]["session_config"]); }
  void output(int pin, int value = 1) {
    ok("gpio.setup", "{\"pin\":" + std::to_string(pin) + ",\"mode\":\"output\"}");
    ok("gpio.write", "{\"pin\":" + std::to_string(pin) + ",\"value\":" + std::to_string(value) + "}");
  }
  void assertStoredConfig(const std::string& expected) {
    JsonDocument state;
    require(!deserializeJson(state, hardware.state), "valid persisted state");
    require(json(state["config"]) == expected && savedConfig() == expected,
            "runtime/maintenance/program must not replace persistent definitions");
  }
};

void saved_definitions_do_not_claim_new_program_pins() {
  Fixture f; f.open(); f.save();
  const std::string saved = f.savedConfig();
  f.nextProgram();
  const auto preview_reply = f.ok("device.status");
  const auto preview = preview_reply["data"]["display"];
  require(preview["configured"] == true && preview["saved_configured"] == true &&
          preview["claimed"] == false && preview["width"] == 160 && preview["height"] == 128,
          "saved screen remains a UI reference without claiming GPIO");
  // Keep this before the new capability/schema assertions: old firmware fails
  // for the actual unwanted ownership, rather than only an absent API field.
  for (int pin : {4, 5, 6, 7, 15, 16, 14}) {
    f.output(pin);
    require(f.owner(pin) == "gpio", "independent program can claim unused saved GPIO" + std::to_string(pin));
  }
  require(f.savedConfig() == saved, "opening another program preserves saved definitions");
  auto config = f.ok("config.get");
  require(config["data"]["session_config"]["servos"].as<JsonArrayConst>().size() == 0 &&
          config["data"]["session_config"]["display"].isNull(), "unused saved peripherals absent from session config");
  Fixture boot(f.hardware.state);
  require(!boot.ok("device.status")["data"]["storage_fault"].as<bool>(), "old saved mapping still loads");
  boot.open();
  for (int pin : {4, 5, 6, 7, 15, 16, 14}) boot.output(pin);
}

void configuration_conflicts_are_atomic_in_both_orders() {
  struct Device { const char* op; const std::string* mapping; int pin; const char* owner; };
  for (const Device device : {Device{"display.configure", &kDisplay, 4, "display"},
                              Device{"servo.configure", &kServo, 14, "servo"},
                              Device{"audio.configure", &kAudio, 42, "audio"}}) {
    Fixture gpioFirst; gpioFirst.open(); gpioFirst.output(device.pin);
    const auto saves = gpioFirst.hardware.saves;
    const auto releases = gpioFirst.hardware.releases;
    const std::string state = gpioFirst.hardware.state;
    auto conflict = gpioFirst.error(device.op, *device.mapping, "RESOURCE_CONFLICT");
    require(conflict["message"].as<std::string>().find(std::to_string(device.pin)) != std::string::npos &&
            conflict["message"].as<std::string>().find("gpio") != std::string::npos,
            "conflict identifies GPIO number and current owner");
    require(gpioFirst.owner(device.pin) == "gpio" && gpioFirst.hardware.digital[device.pin] == 1 &&
            gpioFirst.hardware.saves == saves && gpioFirst.hardware.releases == releases &&
            gpioFirst.hardware.state == state &&
            !gpioFirst.ok("device.status")["data"]["maintenance"].as<bool>(), "failed configure leaves running output and state unchanged");
    gpioFirst.ok("gpio.write", "{\"pin\":" + std::to_string(device.pin) + ",\"value\":0}");
    if (device.pin != 42) {
      gpioFirst.error(device.op, persistence(*device.mapping, true), "RESOURCE_CONFLICT");
      require(gpioFirst.hardware.saves == saves && gpioFirst.hardware.state == state,
              "persistent configure also rejects before a save");
    }

    Fixture deviceFirst; deviceFirst.open(); deviceFirst.ok(device.op, *device.mapping);
    require(deviceFirst.owner(device.pin).find(device.owner) != std::string::npos,
            "explicit configure claims pins before starting hardware");
    deviceFirst.error("gpio.setup", "{\"pin\":" + std::to_string(device.pin) + ",\"mode\":\"output\"}", "RESOURCE_CONFLICT");
    require(deviceFirst.owner(device.pin).find(device.owner) != std::string::npos,
            "reverse-order conflict preserves original owner");
  }
}

void disjoint_configuration_preserves_running_devices() {
  Fixture f; f.open(); f.output(12);
  f.ok("servo.configure", kServo); f.ok("servo.move", R"({"device":"head","angle":90})");
  const int pulse = f.hardware.pulse[14];
  require(pulse == 1500, "configured servo calibration retained");
  f.ok("display.configure", kDisplay); f.ok("display.begin");
  f.ok("audio.configure", kAudio); f.ok("audio.begin");
  require(f.hardware.digital[12] == 1 && f.hardware.pulse[14] == pulse &&
          f.hardware.display_active && f.hardware.audio_active, "disjoint configuration never stops existing outputs");
  require(!f.ok("device.status")["data"]["maintenance"].as<bool>(), "session configure does not enter maintenance");
  require(f.hardware.saves == 0, "temporary device declarations do not write NVS");
}

void pwm_budget_follows_current_screen_declaration() {
  Fixture f; f.open(); f.save(); f.nextProgram();
  require(f.ok("device.info")["data"]["limits"]["pwm_channels"] == 4,
          "unused saved backlight does not reduce PWM budget");
  for (int pin : {8, 9, 10, 11}) f.ok("gpio.setup", "{\"pin\":" + std::to_string(pin) + ",\"mode\":\"pwm\"}");
  f.ok("pwm.write", R"({"pin":8,"duty":25})");
  f.error("display.configure", kDisplay, "RESOURCE_CONFLICT");
  require(f.hardware.pwm[8] == 25 && f.owner(16).empty(), "exhausted PWM declaration is atomic");
  f.ok("gpio.release", R"({"pin":9})");
  f.error("display.configure", kDisplay, "RESOURCE_CONFLICT");
  require(f.hardware.pwm[8] == 25 && f.owner(16).empty(), "a hole in PWM allocation does not free the backlight channel");
  f.ok("gpio.setup", R"({"pin":9,"mode":"pwm","frequency_hz":25000})");
  f.ok("gpio.release", R"({"pin":11})"); f.ok("display.configure", kDisplay);
  require(f.ok("device.info")["data"]["limits"]["pwm_channels"] == 3 && !f.hardware.display_active,
          "explicit not-yet-started backlight reserves its one PWM channel");
  f.error("gpio.setup", R"({"pin":11,"mode":"pwm"})", "RESOURCE_CONFLICT");
  f.ok("gpio.setup", R"({"pin":10,"mode":"pwm","frequency_hz":100000})");
  f.ok("display.begin");
  f.ok("servo.configure", kServo);
  f.ok("servo.move", R"({"device":"head","angle":60})");
  f.ok("pwm.write", R"({"pin":9,"duty":30.5})");
  f.ok("pwm.write", R"({"pin":10,"pulse_us":5})");
  require(f.hardware.display_active && f.hardware.pulse[14] > 0 && f.hardware.pwm[8] == 25 &&
          f.hardware.pwm[9] == 30.5 && f.hardware.pwm[10] == 50,
          "default and two configurable PWM frequencies coexist with display and servo declarations");
}

void session_end_expiry_and_repeated_open_keep_correct_ownership() {
  for (bool expiry : {false, true}) {
    Fixture f; f.open(); f.ok("display.configure", kDisplay); f.ok("servo.configure", kServo);
    f.ok("audio.configure", kAudio); f.output(12);
    f.open();
    require(f.owner(4) == "display" && f.owner(14).find("servo") == 0 &&
            f.owner(42).find("audio") == 0 && f.hardware.digital[12] == 1,
            "idempotent same-session open preserves declarations and output");
    if (expiry) { f.now += ai_maker::kLeaseMs; f.core.tick(f.now); }
    else f.ok("session.close");
    require(!f.ok("device.status")["data"]["session_active"].as<bool>(), "session ends");
    for (int pin : {4, 14, 42, 12}) require(f.owner(pin).empty(), "session end removes unused/current peripheral claims");
    f.session = "new-program"; f.open();
    for (int pin : {4, 14, 42, 12}) f.output(pin);
  }
}

void saved_functions_claim_lazily_and_release_is_not_a_gpio_write() {
  Fixture f; f.open(); f.save(); f.nextProgram(); f.output(4); f.output(14);
  const auto releases = f.hardware.releases;
  f.ok("servo.release", R"({"device":"head"})");
  require(f.hardware.releases == releases && f.hardware.digital[14] == 1 && f.owner(14) == "gpio",
          "release of an unused saved servo cannot release another owner's GPIO");
  f.error("servo.move", R"({"device":"head","angle":90})", "RESOURCE_CONFLICT");
  f.error("display.begin", "{}", "RESOURCE_CONFLICT");
  require(f.hardware.digital[4] == 1 && f.hardware.digital[14] == 1 && !f.hardware.display_active,
          "lazy claims check conflicts before driving or clearing anything");
  f.ok("gpio.release", R"({"pin":4})"); f.ok("display.begin");
  f.ok("gpio.release", R"({"pin":14})"); f.ok("servo.move", R"({"device":"head","angle":90})");
  require(f.owner(4) == "display" && f.hardware.pulse[14] == 1500,
          "legacy saved-name APIs still work when their pins are available");
}

void temporary_config_and_program_never_replace_saved_definitions() {
  Fixture f; f.open(); f.save(); f.nextProgram();
  const std::string saved = f.savedConfig();
  f.ok("display.configure", changed(kDisplay, "sck", 18));
  f.ok("servo.configure", changed(kServo, "pin", 13));
  const std::string runtime = f.sessionConfig();
  require(runtime != saved, "test really uses different temporary mappings");
  f.assertStoredConfig(saved);
  f.ok("maintenance.enter"); f.assertStoredConfig(saved); f.ok("maintenance.exit"); f.assertStoredConfig(saved);
  const std::string body = R"({"schema_version":1,"config":{"schema_version":1,"servos":[]},"steps":[{"op":"gpio.setup","args":{"pin":2,"mode":"output"}},{"op":"gpio.write","args":{"pin":2,"value":1}},{"op":"wait","args":{"ms":1000}}]})";
  f.ok("maintenance.enter");
  f.ok("program.save", "{\"program\":" + body + ",\"loop\":false,\"autostart\":false}");
  f.ok("maintenance.exit"); f.ok("program.start"); f.core.tick(++f.now);
  require(f.hardware.digital[2] == 1, "standalone program used its own config");
  f.assertStoredConfig(saved); f.ok("program.stop");
  require(f.sessionConfig() == runtime, "stopping program restores the caller's temporary declarations");
  f.assertStoredConfig(saved);
}

void overlapping_saved_definitions_are_valid_until_both_are_requested() {
  Fixture f; f.open(); f.ok("display.configure", persistence(kDisplay, true)); f.nextProgram();
  f.ok("servo.configure", persistence(changed(kServo, "pin", 4), true));
  auto saved = f.ok("config.get");
  require(saved["data"]["config"]["display"]["sck"] == 4 &&
          saved["data"]["config"]["servos"][0]["pin"] == 4,
          "individually persisted definitions can reuse a pin in separate programs");
  require(f.owner(4).find("servo") == 0, "only the requested persisted definition is claimed");
  Fixture reboot(f.hardware.state); reboot.open();
  require(!reboot.ok("device.status")["data"]["storage_fault"].as<bool>() && reboot.owner(4).empty(),
          "overlapping unused definitions remain valid across reboot");
  reboot.ok("display.begin");
  reboot.error("servo.move", R"({"device":"head","angle":90})", "RESOURCE_CONFLICT");
  Fixture other(f.hardware.state); other.open();
  other.ok("servo.move", R"({"device":"head","angle":90})");
  other.error("display.begin", "{}", "RESOURCE_CONFLICT");
}

void failed_cleanup_retains_the_actual_claim_until_retry_succeeds() {
  for (bool audio : {false, true}) {
    Fixture f; f.open();
    f.ok(audio ? "audio.configure" : "display.configure", audio ? kAudio : kDisplay);
    f.ok(audio ? "audio.begin" : "display.begin");
    if (audio) f.hardware.audio_release_ok = false;
    else f.hardware.display_release_ok = false;
    const int pin = audio ? 42 : 4;
    f.error("session.close", "{}", "HARDWARE_ERROR");
    require(!f.owner(pin).empty(), "failed teardown keeps its real pin ownership");
    f.session = "later-program";
    f.error("session.open", "{}", "HARDWARE_ERROR");
    require(!f.owner(pin).empty(), "new session cannot erase a faulted peripheral's mapping");
    f.hardware.audio_release_ok = f.hardware.display_release_ok = true;
    f.open(); f.output(pin);
    require(f.owner(pin) == "gpio", "successful teardown retry permits reuse in the new program");
  }
}

void rejected_saved_screen_requests_do_not_claim_pins() {
  Fixture f; f.open(); f.save(); f.nextProgram();
  const auto before = f.sessionConfig();
  const auto saves = f.hardware.saves;
  f.error("display.begin", R"({"unexpected":1})", "INVALID_ARGUMENT");
  f.error("pages.startup", R"({"enabled":true})", "CONFIG_INVALID");
  f.error("pages.show", R"({"id":"missing"})", "DEVICE_NOT_FOUND");
  require(f.sessionConfig() == before && f.hardware.saves == saves,
          "rejected requests cannot publish runtime claims or save settings");
  require(f.owner(4).empty() && f.owner(16).empty(), "rejected screen requests leave pins free");
  require(f.ok("device.info")["data"]["limits"]["pwm_channels"] == 4,
          "rejected screen requests do not reserve a backlight channel");
  f.output(4);
}

void saved_and_session_config_fit_one_protocol_frame() {
  Fixture f; f.open();
  JsonDocument config;
  config["schema_version"] = 1;
  auto servos = config["servos"].to<JsonArray>();
  for (int pin : {11, 12, 13, 14}) {
    JsonDocument definition;
    require(!deserializeJson(definition, kServo), "servo fixture");
    definition["name"] = std::string(23, 's') + std::to_string(pin - 10);
    definition["pin"] = pin;
    servos.add(definition.as<JsonObjectConst>());
  }
  JsonDocument display;
  require(!deserializeJson(display, kDisplay), "display fixture");
  config["display"].set(display.as<JsonObjectConst>());
  f.save(json(config.as<JsonVariantConst>()));
  const auto response = f.ok("config.get");
  require(response["data"]["config"]["servos"].size() == 4 &&
          response["data"]["session_config"]["servos"].size() == 4,
          "both complete configurations are returned");
  require(json(response.as<JsonVariantConst>()).size() < ai_maker::kMaxLine - 64,
          "maximum configurations plus maximum request ID fit the bounded JSONL frame");
}

void system_reservations_and_capability_remain_explicit() {
  Fixture f; f.open();
  require(f.ok("device.info")["data"]["capabilities"]["session_pin_claims"].as<bool>(), "session claim capability advertised");
  for (int pin : {0, 3, 19, 20, 26, 37, 43, 44, 45, 46, ai_maker::kBuiltinRgbPin})
    f.error("gpio.setup", "{\"pin\":" + std::to_string(pin) + ",\"mode\":\"output\"}", "PIN_RESERVED");
  f.error("gpio.setup", R"({"pin":23,"mode":"output"})", "PIN_INVALID");
}
}  // namespace

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
      {"saved_definitions_do_not_claim_new_program_pins", saved_definitions_do_not_claim_new_program_pins},
      {"configuration_conflicts_are_atomic_in_both_orders", configuration_conflicts_are_atomic_in_both_orders},
      {"disjoint_configuration_preserves_running_devices", disjoint_configuration_preserves_running_devices},
      {"pwm_budget_follows_current_screen_declaration", pwm_budget_follows_current_screen_declaration},
      {"session_end_expiry_and_repeated_open_keep_correct_ownership", session_end_expiry_and_repeated_open_keep_correct_ownership},
      {"saved_functions_claim_lazily_and_release_is_not_a_gpio_write", saved_functions_claim_lazily_and_release_is_not_a_gpio_write},
      {"temporary_config_and_program_never_replace_saved_definitions", temporary_config_and_program_never_replace_saved_definitions},
      {"overlapping_saved_definitions_are_valid_until_both_are_requested", overlapping_saved_definitions_are_valid_until_both_are_requested},
      {"failed_cleanup_retains_the_actual_claim_until_retry_succeeds", failed_cleanup_retains_the_actual_claim_until_retry_succeeds},
      {"rejected_saved_screen_requests_do_not_claim_pins", rejected_saved_screen_requests_do_not_claim_pins},
      {"saved_and_session_config_fit_one_protocol_frame", saved_and_session_config_fit_one_protocol_frame},
      {"system_reservations_and_capability_remain_explicit", system_reservations_and_capability_remain_explicit}};
  unsigned failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cerr << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " session pin tests, " << failures << " failures\n";
  return failures ? 1 : 0;
}
