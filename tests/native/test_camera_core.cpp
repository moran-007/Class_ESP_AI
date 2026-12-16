#include "fake_hardware.h"
#include <cassert>
#include <iostream>

namespace {
class CameraHardware : public FakeHardware {
 public:
  std::array<uint8_t, 800> pixels{};
  bool held = false;
  bool streaming = false;
  bool web_enabled = true;
  bool web_running = false;
  bool web_receiving = false;
  const char* web_start_error = nullptr;
  uint32_t clock_ms = 0;
  uint32_t web_start_delay = 0;
  uint32_t web_stop_delay = 0;
  unsigned web_starts = 0;
  std::string wifi_address = "192.0.2.1";
  ai_maker::SdSpec last_sd{};

  const char* captureCamera(ai_maker::CameraFormat format, ai_maker::CameraFrame& result) override {
    assert(format == ai_maker::CameraFormat::Auto);
    held = true;
    result = {pixels.data(), pixels.size(), 20, 20, ai_maker::CameraFormat::Rgb565, 38};
    return nullptr;
  }
  bool releaseCamera() override { held = false; return true; }
  bool sdAvailable() const override { return true; }
  bool wifiAvailable() const override { return true; }
  bool loadWifi(std::string& value) override {
    value = R"({"ssid":"camera-test","password":"test1234"})"; return true;
  }
  bool startWifi(const std::string&, const std::string&) override { return true; }
  std::string wifiIp(const std::string&) override { return wifi_address; }
  const char* startCameraWifi(ai_maker::CameraFormat, std::string& token, uint16_t& port) override {
    streaming = true; token.assign(32, '0'); port = 8492; return nullptr;
  }
  bool loadCameraWebEnabled() override { return web_enabled; }
  bool saveCameraWebEnabled(bool enabled) override { web_enabled = enabled; return true; }
  const char* startCameraWeb(const std::string& local) override {
    assert(!streaming && !web_running && local == wifi_address);
    ++web_starts;
    clock_ms += web_start_delay;
    web_running = web_start_error == nullptr;
    return web_start_error;
  }
  bool cameraWebReceiving(uint32_t) const override { return web_receiving; }
  uint32_t monotonicMs() const override { return clock_ms; }
  bool stopCameraWifi() override {
    if (web_running) clock_ms += web_stop_delay;
    streaming = web_running = false;
    return true;
  }
  ai_maker::SdSnapshot probeSd(const ai_maker::SdSpec& spec) override {
    last_sd = spec;
    return {};
  }
};

JsonDocument call(ai_maker::DeviceCore& core, const char* op, const char* args, uint32_t now = 100) {
  JsonDocument request, settings, reply;
  assert(!deserializeJson(settings, args));
  request["kind"] = "request";
  request["request_id"] = "cam-check";
  request["protocol_version"] = 1;
  request["session_id"] = "test-owner";
  request["op"] = op;
  request["args"].set(settings.as<JsonObjectConst>());
  std::string line;
  serializeJson(request, line);
  const auto result = core.process(line, now);
  assert(result.size() <= ai_maker::kMaxLine && !deserializeJson(reply, result));
  return reply;
}
}  // namespace

int main() {
  CameraHardware hardware;
  ai_maker::DeviceCore core(hardware);
  core.begin();
  assert(call(core, "device.info", "{}")["data"]["capabilities"]["camera"].as<bool>());
  assert(ai_maker::DeviceCore::reservedPin(13) && ai_maker::DeviceCore::reservedPin(38));
  assert(!ai_maker::DeviceCore::reservedPin(14));
  assert(call(core, "camera.capture", R"({"format":"auto"})")["code"] == "SESSION_REQUIRED");
  assert(call(core, "session.open", "{}")["ok"].as<bool>());
  const auto shot = call(core, "camera.capture", R"({"format":"auto"})");
  assert(shot["ok"].as<bool>() && shot["data"]["pixel_format"] == "rgb565" && hardware.held);
  assert(call(core, "camera.capture", R"({"format":"auto"})")["code"] == "RESOURCE_CONFLICT");
  const auto part = call(core, "camera.read", R"({"frame_id":1,"offset":768})");
  assert(part["data"]["bytes"] == 32);
  assert(call(core, "camera.read", R"({"frame_id":1,"offset":800})")["code"] == "INVALID_ARGUMENT");
  assert(call(core, "sd.onboard.probe", "{}")["data"]["bus_width"] == 1);
  assert(hardware.last_sd.clk == 39 && hardware.last_sd.cmd == 38 && hardware.last_sd.d0 == 40 && hardware.held);
  core.tick(100 + ai_maker::kLeaseMs);
  assert(!hardware.held);
  assert(call(core, "session.open", "{}", 8000)["ok"].as<bool>());
  assert(call(core, "camera.read", R"({"frame_id":1,"offset":0})", 8001)["code"] == "CAMERA_FRAME_UNAVAILABLE");
  core.tick(9000);
  const auto stream = call(core, "camera.wifi.start", R"({"format":"rgb565"})", 9001);
  assert(stream["data"]["ip"] == "192.0.2.1" && hardware.streaming);
  assert(call(core, "camera.release", "{}", 9002)["code"] == "RESOURCE_CONFLICT");
  assert(call(core, "wifi.clear", "{}", 9003)["code"] == "RESOURCE_CONFLICT");
  core.tick(9003 + ai_maker::kLeaseMs);
  assert(!hardware.streaming && hardware.web_running);
  assert(call(core, "camera.web.status", "{}", 15100)["data"]["active"] == true);
  assert(call(core, "camera.web.set", R"({"enabled":false})", 15101)["code"] == "SESSION_REQUIRED");
  hardware.web_receiving = true;
  core.tick(15102);
  assert(hardware.led[1] == 8);
  assert(call(core, "session.open", "{}", 15103)["ok"] == true && !hardware.web_running && hardware.led[1] == 0);
  assert(call(core, "camera.web.set", R"({"enabled":1})", 15104)["code"] == "INVALID_ARGUMENT");
  assert(call(core, "camera.web.set", R"({"enabled":false})", 15105)["data"]["enabled"] == false);
  assert(call(core, "session.close", "{}", 15106)["ok"] == true);
  core.tick(20000);
  assert(!hardware.web_running);

  ai_maker::DeviceCore reboot(hardware);
  reboot.begin();
  reboot.tick(100);
  reboot.tick(4000);
  assert(!hardware.web_running && call(reboot, "camera.web.status", "{}", 4100)["data"]["enabled"] == false);
  assert(call(reboot, "session.open", "{}", 4101)["ok"] == true);
  assert(call(reboot, "camera.web.set", R"({"enabled":true})", 4102)["data"]["enabled"] == true);
  assert(call(reboot, "session.close", "{}", 4103)["ok"] == true);
  hardware.web_start_error = "CAMERA_CAPTURE_FAILED";
  hardware.web_start_delay = 4200;
  reboot.tick(4200);
  const auto attempts = hardware.web_starts;
  const auto failure = call(reboot, "camera.web.status", "{}", 8401);
  assert(failure["data"]["error"] == "CAMERA_CAPTURE_FAILED" && hardware.web_starts == attempts);
  hardware.web_start_error = nullptr;
  hardware.web_start_delay = 0;
  reboot.tick(11401);
  assert(hardware.web_running && hardware.web_starts == attempts + 1);
  hardware.wifi_address.clear();
  reboot.tick(11600);
  assert(!hardware.web_running);
  hardware.wifi_address = "192.0.2.2";
  reboot.tick(21600);
  reboot.tick(21700);
  assert(hardware.web_running && call(reboot, "camera.web.status", "{}", 21701)["data"]["ip"] == "192.0.2.2");
  hardware.web_stop_delay = 5200;
  assert(call(reboot, "session.open", "{}", 21702)["ok"] == true && !hardware.web_running);
  assert(call(reboot, "session.heartbeat", "{}", 27703)["ok"] == true);
  std::cout << "PASS CAM frames, session cleanup, standalone restart and fixed SD/pin layout\n";
}
