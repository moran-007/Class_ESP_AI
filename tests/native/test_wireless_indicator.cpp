#include "device_core.h"
#include "fake_hardware.h"
#include <iostream>
#include <stdexcept>

namespace {
void check(bool value, const char* message) {
  if (!value) throw std::runtime_error(message);
}
class IndicatorHardware : public FakeHardware {
 public:
  std::string indicator;
  bool indicator_save_ok = true;
  size_t indicator_saves = 0;
  bool wirelessAvailable() const override { return true; }
  std::string wirelessStatus() const override { return R"({"role":"master","ready":true})"; }
  std::string loadWirelessIndicator() override { return indicator; }
  bool saveWirelessIndicator(const std::string& stored) override {
    ++indicator_saves;
    if (!indicator_save_ok) return false;
    indicator = stored; return true;
  }
};
JsonDocument call(ai_maker::DeviceCore& device, const char* op, const char* args = "{}",
                  const char* session = "usb", uint32_t now = 0) {
  JsonDocument request, arguments, response;
  deserializeJson(arguments, args);
  request["kind"] = "request"; request["protocol_version"] = 1;
  request["request_id"] = "indicator-test"; request["session_id"] = session;
  request["op"] = op; request["args"] = arguments;
  std::string text; serializeJson(request, text);
  check(!deserializeJson(response, device.process(text, now)), "valid indicator response");
  return response;
}
void checkColor(JsonVariantConst value, const std::array<int, 3>& expected, const char* message) {
  check(value["red"] == expected[0] && value["green"] == expected[1] && value["blue"] == expected[2], message);
}

void testConfigurableColors() {
  IndicatorHardware hardware;
  ai_maker::DeviceCore device(hardware); device.begin();
  call(device, "session.open"); call(device, "maintenance.enter");
  const char* colors = R"({"mode":"rgb","brightness":1,"connected_color":{"red":32,"green":31,"blue":30},"traffic_color":{"red":0,"green":32,"blue":0}})";
  auto configured = call(device, "wireless.indicator.configure", colors);
  check(configured["ok"] == true, "custom connected and traffic RGB colors are accepted");
  check(call(device, "device.info")["data"]["capabilities"]["wireless_indicator_colors"] == true,
        "wireless firmware advertises configurable indicator colors");
  checkColor(configured["data"]["indicator"]["connected_color"], {{32, 31, 30}}, "configuration returns the effective connected color");
  checkColor(configured["data"]["indicator"]["traffic_color"], {{0, 32, 0}}, "configuration returns the effective traffic color");
  check(hardware.indicator.size() <= 256 && hardware.indicator.find("connected_color") != std::string::npos &&
        hardware.indicator.find("traffic_color") != std::string::npos, "normalized NVS record contains both effective colors within its bound");
  JsonDocument stored;
  check(!deserializeJson(stored, hardware.indicator), "normalized indicator record is valid JSON");
  checkColor(stored["connected_color"], {{32, 31, 30}}, "explicit channel intensities are persisted without brightness scaling");
  device.updateWirelessIndicator(true, false, 1);
  check(hardware.led == std::array<int, 3>{{0, 0, 0}}, "maintenance suppresses custom colors");
  call(device, "maintenance.exit");
  check(hardware.led == std::array<int, 3>{{32, 31, 30}}, "connected color uses absolute channels, not brightness multiplication");
  device.updateWirelessIndicator(true, true, 2);
  check(hardware.led == std::array<int, 3>{{0, 32, 0}}, "traffic selects its custom RGB color");
  device.updateWirelessIndicator(false, true, 3);
  check(hardware.led == std::array<int, 3>{{0, 0, 0}}, "offline remains black with custom colors");
  const auto persisted = hardware.indicator;
  call(device, "session.close");
  ai_maker::DeviceCore rebooted(hardware); rebooted.begin();
  rebooted.updateWirelessIndicator(true, false, 4);
  check(hardware.led == std::array<int, 3>{{32, 31, 30}} && hardware.indicator == persisted,
        "custom colors survive reboot without rewriting NVS");
  rebooted.updateWirelessIndicator(true, true, 5);
  check(hardware.led == std::array<int, 3>{{0, 32, 0}}, "reboot restores the traffic color too");
  auto status = call(rebooted, "wireless.status");
  checkColor(status["data"]["indicator"]["connected_color"], {{32, 31, 30}}, "wireless status exposes the actual connected channels");
  call(rebooted, "session.open"); call(rebooted, "maintenance.enter");
  const auto saves = hardware.indicator_saves;
  for (const char* args : {
      R"({"mode":"rgb","connected_color":{"red":true,"green":0,"blue":0}})",
      R"({"mode":"rgb","connected_color":{"red":33,"green":0,"blue":0}})",
      R"({"mode":"rgb","connected_color":{"red":-1,"green":0,"blue":0}})",
      R"({"mode":"rgb","connected_color":{"red":1.5,"green":0,"blue":0}})",
      R"({"mode":"rgb","connected_color":{"red":"1","green":0,"blue":0}})",
      R"({"mode":"rgb","connected_color":{"red":0,"green":0}})",
      R"({"mode":"rgb","connected_color":{"red":0,"green":0,"blue":0,"alpha":1}})",
      R"({"mode":"rgb","connected_color":null})", R"({"mode":"rgb","connected_color":[0,0,0]})",
      R"({"mode":"rgb","traffic_color":{"red":0,"green":false,"blue":0}})",
      R"({"mode":"rgb","traffic_color":{"red":0,"green":0}})",
      R"({"mode":"off","connected_color":{"red":0,"green":0,"blue":0}})",
      R"({"mode":"gpio","pin":18,"traffic_color":{"red":0,"green":0,"blue":0}})"})
    check(call(rebooted, "wireless.indicator.configure", args)["code"] == "INVALID_ARGUMENT", "color arguments require exact integer RGB objects on RGB mode only");
  check(hardware.indicator_saves == saves && hardware.indicator == persisted,
        "invalid colors are rejected before touching persistence");
  hardware.indicator_save_ok = false;
  check(call(rebooted, "wireless.indicator.configure", R"({"mode":"rgb","connected_color":{"red":1,"green":2,"blue":3}})")["code"] == "STORAGE_ERROR" &&
        hardware.indicator == persisted, "failed persistence retains the existing color record");
  hardware.indicator_save_ok = true;
  call(rebooted, "maintenance.exit");
  check(hardware.led == std::array<int, 3>{{0, 32, 0}}, "failed save retains the previous runtime traffic color");
  call(rebooted, "maintenance.enter");
  check(call(rebooted, "wireless.indicator.configure", R"({"mode":"rgb","brightness":3,"connected_color":{"red":0,"green":0,"blue":0}})")["ok"] == true,
        "a single connected override and an all-zero color are valid");
  auto partial = call(rebooted, "wireless.status");
  checkColor(partial["data"]["indicator"]["connected_color"], {{0, 0, 0}}, "explicit black remains a valid connected color");
  checkColor(partial["data"]["indicator"]["traffic_color"], {{0, 0, 3}}, "omitted traffic color uses brightness-derived blue");
  check(call(rebooted, "wireless.indicator.configure", R"({"mode":"rgb","brightness":5,"traffic_color":{"red":9,"green":8,"blue":7}})")["ok"] == true,
        "a single traffic override is valid");
  partial = call(rebooted, "wireless.status");
  checkColor(partial["data"]["indicator"]["connected_color"], {{0, 5, 0}}, "omitted connected color uses brightness-derived green");
  checkColor(partial["data"]["indicator"]["traffic_color"], {{9, 8, 7}}, "traffic override keeps its absolute values");
  check(call(rebooted, "wireless.indicator.configure", R"({"mode":"rgb"})")["ok"] == true,
        "a legacy configuration without brightness or colors still works");
  partial = call(rebooted, "wireless.status");
  checkColor(partial["data"]["indicator"]["connected_color"], {{0, 8, 0}}, "omitted brightness keeps default green8");
  checkColor(partial["data"]["indicator"]["traffic_color"], {{0, 0, 8}}, "omitted brightness keeps default blue8");
  hardware.output_ok = false;
  check(call(rebooted, "wireless.indicator.configure", colors)["code"] == "HARDWARE_ERROR",
        "old output release failure remains explicit after saving new colors");
  hardware.output_ok = true;
  partial = call(rebooted, "wireless.status");
  checkColor(partial["data"]["indicator"]["connected_color"], {{0, 8, 0}}, "release failure retains old runtime colors and ownership");
  check(partial["data"]["indicator"]["owner"] == "wireless_indicator", "cleanup failure retains the old owner");
  call(rebooted, "maintenance.exit");
  check(hardware.led == std::array<int, 3>{{0, 0, 8}}, "release failure cannot switch runtime traffic to the new persisted color");

  for (int brightness : {1, 8, 32}) {
    IndicatorHardware legacy;
    legacy.indicator = "{\"mode\":\"rgb\",\"brightness\":" + std::to_string(brightness) + "}";
    const auto old_record = legacy.indicator;
    ai_maker::DeviceCore old(legacy); old.begin(); old.updateWirelessIndicator(true, false, 1);
    check(legacy.led == std::array<int, 3>{{0, brightness, 0}}, "legacy brightness-only NVS retains connected green");
    old.updateWirelessIndicator(true, true, 2);
    check(legacy.led == std::array<int, 3>{{0, 0, brightness}} && legacy.indicator == old_record,
          "legacy brightness-only NVS retains traffic blue without rewriting storage");
  }
}
}

int main() {
  testConfigurableColors();
  IndicatorHardware hardware;
  ai_maker::DeviceCore device(hardware); device.begin();
  check(call(device, "device.info")["data"]["capabilities"]["wireless_indicator"] == true,
        "wireless firmware advertises the independent indicator capability");
  check(call(device, "wireless.indicator.configure", R"({"mode":"rgb"})")["code"] == "SESSION_REQUIRED",
        "indicator configuration requires a local owning session");
  call(device, "session.open");
  check(call(device, "wireless.indicator.configure", R"({"mode":"rgb"})")["code"] == "MAINTENANCE_REQUIRED",
        "indicator configuration requires maintenance");
  call(device, "maintenance.enter");
  for (const char* args : {R"({"mode":"rgb","brightness":true})", R"({"mode":"rgb","brightness":0})",
                         R"({"mode":"rgb","brightness":33})", R"({"mode":"rgb","brightness":null})",
                         R"({"mode":"rgb","pin":18})", R"({"mode":"gpio","pin":true})",
                         R"({"mode":"gpio","pin":0})", R"({"mode":"gpio","pin":3})",
                         R"({"mode":"gpio","pin":18,"active_low":true})", R"({"mode":"off","brightness":8})"})
    check(call(device, "wireless.indicator.configure", args)["code"] == "INVALID_ARGUMENT", "strict indicator arguments");
  check(hardware.indicator_saves == 0, "bad indicator configurations never write NVS");
  auto configured = call(device, "wireless.indicator.configure", R"({"mode":"rgb"})");
  check(configured["ok"] == true && configured["data"]["saved"] == true &&
        configured["data"]["reboot_required"] == false && configured["data"]["indicator"]["brightness"] == 8,
        "RGB configuration is independently saved with default brightness and takes effect without reboot");
  check(configured["data"]["indicator"]["pin"].isUnbound(), "RGB response carries no GPIO pin");
  device.updateWirelessIndicator(true, false, 10);
  check(hardware.led == std::array<int, 3>{{0, 0, 0}}, "maintenance holds connected RGB dark");
  call(device, "maintenance.exit");
  check(hardware.led == std::array<int, 3>{{0, 8, 0}}, "connected RGB is steady green without a Python session update");
  const auto writes = hardware.led_writes;
  device.updateWirelessIndicator(true, false, 11);
  check(hardware.led_writes == writes, "unchanged facts do not continuously rewrite the RGB driver");
  device.updateWirelessIndicator(true, true, 12);
  check(hardware.led == std::array<int, 3>{{0, 0, 8}}, "authenticated application traffic is blue");
  hardware.output_ok = false;
  device.updateWirelessIndicator(true, false, 12);
  check(call(device, "wireless.status")["data"]["indicator"]["state"] == "error",
        "indicator driver failure remains visible without releasing ownership");
  hardware.output_ok = true;
  device.updateWirelessIndicator(true, true, 12);
  check(call(device, "wireless.status")["data"]["indicator"]["error"] == "",
        "recovery rewrites even the previous color after an intervening driver failure");
  device.updateWirelessIndicator(false, true, 13);
  check(hardware.led == std::array<int, 3>{{0, 0, 0}}, "offline always wins over a traffic indication");
  device.updateWirelessIndicator(true, false, 14);
  check(call(device, "led.off")["code"] == "RESOURCE_CONFLICT", "reserved RGB refuses ordinary LED operations");
  call(device, "outputs.stop");
  call(device, "session.close");
  check(hardware.led == std::array<int, 3>{{0, 8, 0}}, "application cleanup does not permanently clear the system indicator");
  auto status = call(device, "wireless.status");
  check(status["data"]["indicator"]["state"] == "connected" &&
        status["data"]["indicator"]["owner"] == "wireless_indicator" &&
        status["data"]["indicator"]["physical_verified"] == false, "status reports commanded system ownership");

  call(device, "session.open"); call(device, "maintenance.enter");
  hardware.indicator_save_ok = false;
  const auto before = hardware.indicator;
  check(call(device, "wireless.indicator.configure", R"({"mode":"gpio","pin":18})")["code"] == "STORAGE_ERROR" &&
        hardware.indicator == before && hardware.modes[18] == ai_maker::PinMode::Unset,
        "failed persistence leaves the existing spec and new GPIO untouched");
  hardware.indicator_save_ok = true;
  check(call(device, "wireless.indicator.configure", R"({"mode":"gpio","pin":18})")["ok"] == true,
        "replace RGB by a dedicated external GPIO");
  call(device, "maintenance.exit");
  check(hardware.digital[18] == 1 && hardware.led == std::array<int, 3>{{0, 0, 0}}, "new high-active GPIO lights and old RGB is extinguished");
  device.updateWirelessIndicator(true, true, 20);
  check(hardware.digital[18] == 0, "external GPIO dims during a traffic pulse");
  device.updateWirelessIndicator(true, false, 21);
  check(call(device, "gpio.setup", R"({"pin":18,"mode":"output"})")["code"] == "RESOURCE_CONFLICT" &&
        call(device, "gpio.release", R"({"pin":18})")["code"] == "RESOURCE_CONFLICT", "ordinary GPIO cannot reconfigure or release the indicator");
  auto pins = call(device, "pins.list");
  bool found = false;
  const auto listed_pins = pins["data"]["pins"].as<JsonArrayConst>();
  for (JsonObjectConst pin : listed_pins)
    if (pin["pin"] == 18) found = pin["owner"] == "wireless_indicator";
  check(found, "GPIO inventory exposes the indicator owner");
  call(device, "maintenance.enter");
  check(call(device, "config.apply", R"({"expected_revision":0,"config":{"schema_version":1,"servos":[{"name":"blocked","pin":18,"min_angle":30,"max_angle":150,"min_pulse_us":500,"max_pulse_us":2500}]}})")["code"] == "RESOURCE_CONFLICT",
        "servo mapping cannot claim the system indicator GPIO");
  check(call(device, "config.apply", R"({"expected_revision":0,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7735s_128x160","sck":18,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}}})")["code"] == "RESOURCE_CONFLICT",
        "display mapping cannot claim the system indicator GPIO");
  check(call(device, "audio.configure", R"({"bclk":18,"ws":9,"din":10,"dout":-1,"sd":-1,"mic_channel":"left","volume":50})")["code"] == "RESOURCE_CONFLICT",
        "audio mapping cannot claim the system indicator GPIO");
  check(call(device, "wireless.indicator.configure", R"({"mode":"off"})")["ok"] == true &&
        hardware.modes[18] == ai_maker::PinMode::Unset && hardware.digital[18] == 0,
        "disabling safely extinguishes and releases the previous GPIO");
  call(device, "maintenance.exit");
  check(call(device, "gpio.setup", R"({"pin":18,"mode":"output"})")["ok"] == true,
        "ordinary GPIO works after explicit indicator disable");

  IndicatorHardware saved;
  const char* program = R"({"schema_version":1,"config":{"schema_version":1,"servos":[]},"steps":[{"op":"gpio.setup","args":{"pin":12,"mode":"output"}},{"op":"gpio.write","args":{"pin":12,"value":1}},{"op":"led.set","args":{"red":8,"green":0,"blue":0}},{"op":"wait","args":{"ms":1000}}]})";
  ai_maker::DeviceCore original(saved); original.begin();
  call(original, "session.open"); call(original, "maintenance.enter");
  const std::string save = std::string("{\"program\":") + program + ",\"loop\":true,\"autostart\":true}";
  check(call(original, "program.save", save.c_str())["ok"] == true, "save an existing student LED program");
  const auto program_record = saved.program_state;
  check(call(original, "wireless.indicator.configure", R"({"mode":"rgb","brightness":4})")["ok"] == true &&
        saved.program_state == program_record, "enabling RGB in maintenance preserves an existing conflicting program and its policy");
  call(original, "maintenance.exit");
  check(call(original, "program.start")["code"] == "RESOURCE_CONFLICT" && saved.digital[12] == 0 && saved.digital_writes == 0,
        "program preflight refuses conflict before executing any early instruction");
  call(original, "session.close");
  ai_maker::DeviceCore rebooted(saved); rebooted.begin(); rebooted.tick(1);
  check(call(rebooted, "program.info")["data"]["enabled"] == true &&
        call(rebooted, "program.info")["data"]["loop"] == true &&
        call(rebooted, "program.info")["data"]["running"] == false &&
        call(rebooted, "program.info")["data"]["error"].as<std::string>().find("RESOURCE_CONFLICT") != std::string::npos &&
        saved.program_state == program_record && saved.digital_writes == 0,
        "boot preflight retains the saved program and enabled/loop policy without executing a partial program");
  rebooted.updateWirelessIndicator(true, false, 2);
  check(saved.led == std::array<int, 3>{{0, 4, 0}}, "saved indicator configuration loads independently after reboot");

  IndicatorHardware collision;
  collision.state = R"({"state_version":1,"revision":1,"maintenance":false,"config":{"schema_version":1,"servos":[{"name":"student","pin":18,"min_angle":30,"max_angle":150,"min_pulse_us":500,"max_pulse_us":2500}],"display":{"panel":"st7735s_128x160","sck":18,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}}})";
  collision.indicator = R"({"mode":"gpio","pin":18})";
  const auto student_state = collision.state;
  ai_maker::DeviceCore preserved(collision); preserved.begin(); preserved.updateWirelessIndicator(true, false, 0);
  check(collision.state == student_state && collision.modes[18] == ai_maker::PinMode::Output &&
        call(preserved, "device.status")["data"]["maintenance"] == false &&
        call(preserved, "wireless.status")["data"]["indicator"]["mode"] == "gpio",
        "unused saved definitions do not prevent the system indicator from claiming its GPIO");
  call(preserved, "session.open");
  check(call(preserved, "servo.move", R"({"device":"student","angle":90})")["code"] == "RESOURCE_CONFLICT" &&
        call(preserved, "display.begin")["code"] == "RESOURCE_CONFLICT" &&
        call(preserved, "servo.configure", R"({"name":"temporary","pin":18,"min_angle":30,"max_angle":150,"min_pulse_us":500,"max_pulse_us":2500})")["code"] == "RESOURCE_CONFLICT" &&
        call(preserved, "display.configure", R"({"panel":"st7735s_128x160","sck":18,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60})")["code"] == "RESOURCE_CONFLICT",
        "lazy saved and temporary peripheral claims cannot take the system indicator GPIO");
  check(collision.servo_writes == 0 && !collision.display_active && collision.state == student_state &&
        collision.digital[18] == 1 &&
        call(preserved, "device.status")["data"]["display"]["claimed"] == false,
        "rejected requests preserve saved definitions, indicator level and peripheral ownership");
  IndicatorHardware bus;
  ai_maker::DeviceCore bus_device(bus); bus_device.begin();
  call(bus_device, "session.open");
  constexpr auto i2c = R"({"sda":12,"scl":13,"frequency":100000})";
  constexpr auto indicator = R"({"mode":"gpio","pin":12})";
  check(call(bus_device, "i2c.setup", i2c)["ok"] == true, "I2C claims its pins");
  bus.peripheral_stop_ok = false;
  check(call(bus_device, "maintenance.enter")["code"] == "HARDWARE_ERROR", "a bus cleanup failure remains visible");
  check(call(bus_device, "wireless.indicator.configure", indicator)["code"] == "RESOURCE_CONFLICT",
        "a wireless indicator cannot claim a bus awaiting cleanup");
  bus.peripheral_stop_ok = true;
  check(call(bus_device, "i2c.release")["ok"] == true &&
        call(bus_device, "wireless.indicator.configure", indicator)["ok"] == true &&
        call(bus_device, "maintenance.exit")["ok"] == true, "a released pin can become the wireless indicator");
  check(call(bus_device, "i2c.setup", i2c)["code"] == "RESOURCE_CONFLICT",
        "a new bus cannot take the wireless indicator signal");
  std::cout << "Wireless indicator: strict config, persistence, RGB/GPIO lifecycle, resource arbitration and program preflight passed\n";
}
