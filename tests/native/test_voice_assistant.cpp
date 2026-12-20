#include "fake_hardware.h"

#include <algorithm>
#include <cassert>
#include <iostream>
#include <utility>

using namespace ai_maker;

namespace {

class VoiceHardware : public FakeHardware {
 public:
  std::string settings, last_text;
  bool clock_enabled = false, clock_valid = false;
  bool connected = true, network_waiting = false, save_voice = true, sd_cleanup_ok = true;
  unsigned submissions = 0, cancellations = 0;
  VoiceGatewayResult result;

  bool wifiAvailable() const override { return true; }
  bool loadWifi(std::string& stored) override {
    stored = R"({"ssid":"fixture","password":"fixture-pass"})";
    return true;
  }
  bool startWifi(const std::string&, const std::string&) override { return true; }
  bool stopWifi() override { return true; }
  std::string wifiIp(const std::string&) override { return connected ? "192.168.1.51" : ""; }

  bool clockAvailable() const override { return true; }
  bool loadClock(std::string&) override { return true; }
  bool applyClock(const ClockSpec& value) override { clock_enabled = value.enabled; return true; }
  ClockSnapshot clockStatus() const override {
    ClockSnapshot snapshot;
    snapshot.valid = clock_enabled && clock_valid;
    snapshot.epoch = snapshot.valid ? 1800000000 : 0;
    return snapshot;
  }

  bool loadVoiceAssistant(std::string& record) override { record = settings; return true; }
  bool saveVoiceAssistant(const std::string& record) override {
    if (!save_voice) return false;
    settings = record;
    return true;
  }
  VoicePcm allocateVoicePcm(size_t size) override {
    return {std::unique_ptr<uint8_t, VoicePcmDeleter>(static_cast<uint8_t*>(std::malloc(size))), size};
  }
  bool startVoiceDialogue(const StandaloneVoiceConfig& config, VoicePcm pcm) override {
    assert(!network_waiting);
    assert(config.api_key == "fixture-voice-key");
    assert(config.protocol == "voice_gateway_v1");
    assert(pcm.size == 32000 && pcm.data);
    ++submissions;
    network_waiting = true;
    return true;
  }
  VoiceGatewayResult takeVoiceDialogue() override {
    if (result.state == VoiceGatewayState::Idle) {
      VoiceGatewayResult waiting;
      waiting.state = VoiceGatewayState::Waiting;
      return waiting;
    }
    network_waiting = false;
    return std::exchange(result, {});
  }
  void cancelVoiceDialogue() override {
    if (network_waiting) ++cancellations;
    network_waiting = false;
    result = {};
  }
  bool sdAvailable() const override { return true; }
  SdSnapshot probeSd(const SdSpec&) override {
    SdSnapshot snapshot;
    snapshot.tested = true;
    snapshot.cleanup_ok = sd_cleanup_ok;
    return snapshot;
  }
  bool releaseSd() override { return sd_cleanup_ok; }
  bool textDisplay(int x, int y, const std::string& text, uint16_t color) override {
    last_text = text;
    return FakeHardware::textDisplay(x, y, text, color);
  }
};

constexpr char kDisplayState[] = R"({
  "state_version":1,"revision":1,"maintenance":false,
  "config":{"schema_version":1,"servos":[],"display":{"panel":"st7789_240x320",
  "sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":-1,"rotation":3,"invert":true,"brightness":100}}
})";

constexpr char kSettings[] = R"({
  "enabled":true,"protocol":"voice_gateway_v1","url":"https://voice.example",
  "api_key":"fixture-voice-key","username":"fixture-user","device_id":"fixture-device",
  "button_pin":2,"record_seconds":1,
  "audio":{"bclk":42,"ws":41,"din":21,"dout":40,"sd":39,"mic_channel":"left","volume":20}
})";

JsonDocument call(DeviceCore& core, uint32_t now, const char* op, const char* args = "{}", bool usb = true) {
  JsonDocument request, input, response;
  assert(!deserializeJson(input, args));
  request["kind"] = "request"; request["protocol_version"] = 1; request["request_id"] = "voice-test";
  if (usb) request["session_id"] = "usb-test";
  request["op"] = op; request["args"].set(input.as<JsonVariantConst>());
  std::string line;
  serializeJson(request, line);
  assert(!deserializeJson(response, core.process(line, now)));
  return response;
}

std::string state(DeviceCore& core, uint32_t now) {
  auto reply = call(core, now, "voice.assistant.status", "{}", false);
  assert(reply["ok"] == true);
  assert(reply["data"]["physical_verified"] == false);
  return reply["data"]["state"].as<std::string>();
}

void press(VoiceHardware& hw, DeviceCore& core, uint32_t now) {
  hw.digital[2] = 1; core.tick(now); core.tick(now + 40);
  hw.digital[2] = 0; core.tick(now + 80); core.tick(now + 120);
}

void voice_waits_for_sd_cleanup(int conflicting_pin, bool expire_lease) {
  VoiceHardware hw;
  hw.state = kDisplayState;
  hw.clock_valid = true;
  DeviceCore core(hw);
  core.begin();
  assert(call(core, 1, "session.open")["ok"] == true);
  assert(call(core, 2, "voice.assistant.configure", kSettings)["ok"] == true);
  hw.sd_cleanup_ok = false;
  JsonDocument sd;
  assert(!deserializeJson(sd, R"({"clk":1,"cmd":8,"d0":13,"d1":2,"d2":9,"d3":12,"cd":-1,"frequency_khz":20000})"));
  sd["d1"] = conflicting_pin;
  std::string arguments;
  serializeJson(sd, arguments);
  assert(call(core, 3, "sd.probe", arguments.c_str())["data"]["pins_claimed"] == true);

  if (!expire_lease) assert(call(core, 4, "session.close")["code"] == "HARDWARE_ERROR");
  const uint32_t now = 5 + (expire_lease ? kLeaseMs : 0);
  core.tick(now);
  const auto status = call(core, now, "voice.assistant.status", "{}", false);
  const auto voice = status["data"].as<JsonObjectConst>();
  assert(voice["active"] == false && voice["error"] == "RESOURCE_CONFLICT");
  assert(!hw.display_active && hw.modes[2] == PinMode::Unset && hw.audio_capture_starts == 0);
  assert(call(core, now, "sd.status", "{}", false)["data"]["pins_claimed"] == true);

  hw.sd_cleanup_ok = true;
  assert(call(core, now + 1, "session.open")["ok"] == true);
  assert(call(core, now + 2, "session.close")["ok"] == true);
  core.tick(now + 1100);
  assert(state(core, now + 1101) == "ready" && hw.modes[2] == PinMode::InputPullup);
}

}  // namespace

int main() {
  VoiceHardware hw;
  hw.state = kDisplayState;
  DeviceCore core(hw);
  core.begin();
  assert(state(core, 0) == "disabled");
  assert(call(core, 1, "device.info")["data"]["capabilities"]["standalone_voice"] == true);
  assert(call(core, 2, "voice.assistant.configure", kSettings, false)["code"] == "SESSION_REQUIRED");
  assert(call(core, 3, "session.open")["ok"] == true);

  std::string conflict = kSettings;
  conflict.replace(conflict.find("\"button_pin\":2"), 14, "\"button_pin\":4");
  assert(call(core, 4, "voice.assistant.configure", conflict.c_str())["code"] == "RESOURCE_CONFLICT");
  assert(hw.settings.empty());

  const auto saved = call(core, 5, "voice.assistant.configure", kSettings);
  assert(saved["ok"] == true && saved["data"]["state"] == "paused");
  assert(saved["data"]["api_key"].isNull() && saved["data"]["username"].isNull() && saved["data"]["device_id"].isNull());
  assert(hw.clock_enabled && !hw.settings.empty());
  assert(call(core, 6, "session.close")["ok"] == true);

  // Starting with the button held cannot trigger recording. Network time is
  // enabled for TLS without saving another user clock configuration.
  core.tick(20); core.tick(60);
  assert(state(core, 61) == "waiting_clock");
  hw.clock_valid = true;
  core.tick(70);
  assert(state(core, 71) == "ready" && hw.audio_capture_starts == 0);
  press(hw, core, 100);
  assert(state(core, 221) == "recording");
  for (uint32_t t = 230; t < 750; t += 10) core.tick(t);
  assert(state(core, 750) == "waiting_reply" && hw.submissions == 1);

  // The gateway supplies a transcript, reply and short PCM. Held button
  // leaves the reply displayed and never submits a second request.
  hw.result.state = VoiceGatewayState::Complete;
  hw.result.recognized_text = "你是谁";
  hw.result.answer_text = "你好";
  hw.result.audio = hw.allocateVoicePcm(800);
  std::fill_n(hw.result.audio.data.get(), hw.result.audio.size, 12);
  core.tick(751);
  assert(state(core, 752) == "playing" && hw.last_text.find("你好") != std::string::npos);
  core.tick(760); core.tick(770); core.tick(810);
  assert(state(core, 811) == "ready" && hw.submissions == 1 && hw.audio_finishes == 1);
  assert(hw.audio_written == std::vector<uint8_t>(800, 12));

  // USB preempts an in-flight request, releasing the screen/GPIO/audio.
  press(hw, core, 900);
  for (uint32_t t = 1030; t < 1550; t += 10) core.tick(t);
  assert(hw.submissions == 2 && hw.network_waiting);
  assert(call(core, 1550, "session.open")["ok"] == true);
  assert(state(core, 1551) == "paused" && hw.cancellations == 1 && !hw.audio_active && !hw.display_active);
  assert(hw.modes[2] == PinMode::Unset);
  assert(call(core, 1552, "voice.assistant.configure", R"({"enabled":false})")["ok"] == true);
  assert(state(core, 1553) == "disabled" && hw.settings.empty() && !hw.clock_enabled);

  JsonDocument custom;
  assert(!deserializeJson(custom, kSettings));
  custom["url"] = "https://chat.example/api/ask";
  custom["protocol"] = "custom_json";
  custom["device_id"] = "";
  custom["button_pin"] = 0;  // BOOT as an input after boot.
  auto direct = custom["direct"].to<JsonObject>();
  direct["model"] = "";
  direct["speech_url"] = "https://speech.example/v1";
  direct["speech_api_key"] = "fixture-speech-key";
  direct["stt_model"] = "whisper-1";
  direct["tts_model"] = "tts-1";
  direct["tts_voice"] = "alloy";
  direct["auth_header"] = "X-API-Key";
  direct["prompt_field"] = "question";
  direct["reply_path"] = "data.answers.0.text";
  std::string profile;
  serializeJson(custom, profile);
  const auto configured = call(core, 1554, "voice.assistant.configure", profile.c_str());
  assert(configured["ok"] == true && configured["data"]["button_pin"] == 0);
  assert(configured["data"]["direct"]["reply_path"] == "data.answers.0.text");
  assert(configured["data"]["direct"]["speech_api_key"].isNull());
  assert(hw.settings.find("fixture-speech-key") != std::string::npos);
  assert(call(core, 1555, "session.close")["ok"] == true);

  VoiceHardware rebooted;
  rebooted.state = hw.state;
  rebooted.settings = hw.settings;
  rebooted.clock_valid = true;
  DeviceCore booted_core(rebooted);
  booted_core.begin();
  booted_core.tick(20);
  assert(state(booted_core, 21) == "ready" && rebooted.modes[0] == PinMode::InputPullup);
  assert(rebooted.audio_capture_starts == 0);

  voice_waits_for_sd_cleanup(2, false);
  voice_waits_for_sd_cleanup(42, true);
  std::cout << "Standalone voice board flow passed\n";
}
