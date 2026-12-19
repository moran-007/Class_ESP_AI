#include "fake_hardware.h"
#include <algorithm>
#include <cassert>
#include <iostream>
#include <map>
#include <memory>

namespace {

class DiagnosticHardware : public FakeHardware {
 public:
  unsigned boot = 0, probes = 0, captures = 0, clock_requests = 0;
  bool mounted = false, bad_readback = false, sd_cleanup_ok = true;
  bool board_cam = false, camera_held = false, camera_web_allowed = false;
  bool join_wifi = false, dashboard_started = false, allow_dashboard = true;
  bool ntp_available = false, clock_pending = false, clock_connected = false;
  uint32_t expected_crc = 0;
  std::string current_dir, pending_file, pending_bytes, indicator;
  std::map<std::string, std::string> files;
  std::vector<uint8_t> image = std::vector<uint8_t>(160 * 120 * 2, 255);
  ai_maker::SdSpec last_sd;

  std::string bootId() const override { return std::to_string(boot); }
  bool sdAvailable() const override { return true; }
  bool sdFilesAvailable() const override { return true; }
  ai_maker::SdSnapshot probeSd(const ai_maker::SdSpec& spec) override {
    ++probes; last_sd = spec;
    ai_maker::SdSnapshot report;
    report.tested = report.read_ok = report.initialized = true;
    report.sector_size = 512;
    return report;
  }
  ai_maker::SdSnapshot mountSd(const ai_maker::SdSpec& spec) override {
    auto report = probeSd(spec);
    mounted = report.filesystem_mounted = true;
    return report;
  }
  bool sdFilesystemMounted() const override { return mounted; }
  bool releaseSd() override { if (!sd_cleanup_ok) return false; mounted = false; return true; }
  ai_maker::SdFileResult sdCreateDirectory(const std::string& name) override {
    assert(mounted && name.size() == 24);
    current_dir = "/ai_maker_test/" + name;
    ai_maker::SdFileResult result;
    result.ok = true; result.path = current_dir;
    return result;
  }
  ai_maker::SdFileResult sdUploadBegin(const std::string& path, uint32_t size, uint32_t crc) override {
    assert(mounted && path == current_dir + "/program.txt" && !files.count(path));
    pending_file = path; expected_crc = crc; pending_bytes.clear();
    ai_maker::SdFileResult result;
    result.ok = true; result.path = path; result.size = size;
    return result;
  }
  ai_maker::SdFileResult sdUploadChunk(uint32_t offset, const std::string& text) override {
    assert(mounted && !pending_file.empty() && offset == 0);
    pending_bytes = text;
    ai_maker::SdFileResult result;
    result.ok = true; result.next_offset = text.size();
    return result;
  }
  ai_maker::SdFileResult sdUploadCommit() override {
    assert(mounted && !pending_file.empty() && ai_maker::pageCrc32(pending_bytes) == expected_crc);
    files.emplace(pending_file, pending_bytes);
    ai_maker::SdFileResult result;
    result.ok = true; result.path = pending_file; result.size = pending_bytes.size(); result.crc32 = expected_crc;
    pending_file.clear();
    return result;
  }
  ai_maker::SdFileResult sdReadFile(const std::string& path, uint32_t offset, uint32_t bytes) override {
    assert(mounted && files.count(path) && offset == 0 && bytes == files[path].size());
    ai_maker::SdFileResult result;
    result.ok = result.eof = true; result.size = bytes;
    result.data = bad_readback ? std::string(bytes, '?') : files[path];
    return result;
  }
  std::string loadCameraConfig() override { return board_cam ? R"({"profile":"n16r8-cam"})" : ""; }
  const char* captureCamera(ai_maker::CameraFormat format, ai_maker::CameraFrame& frame) override {
    assert(board_cam && !camera_held && !camera_web_allowed);
    camera_held = true; ++captures;
    if (format == ai_maker::CameraFormat::Jpeg) {
      static const uint8_t jpeg[] = {0xff, 0xd8, 0xff, 0xc0, 0, 8, 8, 0, 120, 0, 160, 0, 0xff, 0xd9};
      frame = {jpeg, sizeof(jpeg), 160, 120, format, ai_maker::kOv3660Pid, 0};
    } else {
      frame = {image.data(), image.size(), 160, 120, ai_maker::CameraFormat::Rgb565, ai_maker::kOv3660Pid, 0};
    }
    return nullptr;
  }
  bool releaseCamera() override { camera_held = false; return true; }
  bool wifiAvailable() const override { return true; }
  bool loadWifi(std::string& value) override {
    value = R"({"ssid":"bench-fixture","password":""})"; return true;
  }
  bool startWifi(const std::string& name, const std::string&) override { return name == "bench-fixture"; }
  std::string wifiIp(const std::string&) override { return join_wifi ? "192.0.2.7" : ""; }
  const char* startDashboard(const std::string& address) override {
    assert(address == "192.0.2.7");
    dashboard_started = allow_dashboard;
    return dashboard_started ? nullptr : "WEB_BIND_FAILED";
  }
  void enableDashboardCamera(bool enabled) override { camera_web_allowed = enabled; }
  bool wirelessAvailable() const override { return true; }
  std::string loadWirelessIndicator() override { return indicator; }
  bool clockAvailable() const override { return true; }
  bool loadClock(std::string& value) override {
    value = R"({"schema_version":1,"enabled":true,"timezone_minutes":0,"server":"clock.test"})";
    return true;
  }
  bool applyClock(const ai_maker::ClockSpec& spec) override { return spec.enabled; }
  bool requestClockSync() override { ++clock_requests; clock_pending = true; return true; }
  void serviceClock(bool online) override {
    clock_connected = online;
    if (online && ntp_available) clock_pending = false;
  }
  ai_maker::ClockSnapshot clockStatus() const override {
    ai_maker::ClockSnapshot clock;
    clock.connected = clock_connected; clock.sync_pending = clock_pending;
    clock.valid = clock_connected && !clock_pending && ntp_available;
    clock.source = clock.valid ? "ntp" : "none";
    clock.epoch = clock.valid ? 1790000000 : 0;
    clock.local = clock.valid ? "2026-09-21T14:13:20" : "";
    return clock;
  }
};

const std::string kWait = R"({"op":"wait","args":{"ms":500}})";
const std::string kDisplay = R"({"schema_version":1,"servos":[],"display":{"panel":"st7789_240x320","sck":14,"mosi":21,"cs":47,"dc":41,"rst":42,"backlight":-1,"rotation":1,"invert":true,"brightness":100}})";
const std::string kAudioTone = R"({"op":"test.audio","args":{"mode":"tone","bclk":42,"ws":41,"din":-1,"dout":40,"sd":39,"mic_channel":"left","volume":15,"frequency":440,"duration_ms":100,"min_peak":0}})";
const std::string kAudioRecord = R"({"op":"test.audio","args":{"mode":"record","bclk":42,"ws":41,"din":21,"dout":-1,"sd":-1,"mic_channel":"left","volume":0,"frequency":440,"duration_ms":100,"min_peak":1000}})";
const std::string kAudioEcho = R"({"op":"test.audio","args":{"mode":"echo","bclk":42,"ws":41,"din":21,"dout":40,"sd":39,"mic_channel":"left","volume":15,"frequency":440,"duration_ms":100,"min_peak":1000}})";
const std::string kSdFiles = R"({"op":"test.sd","args":{"mode":"files","clk":1,"cmd":8,"d0":13,"d1":2,"d2":9,"d3":12,"cd":-1,"frequency_khz":20000,"text":"sample\n"}})";
const std::string kSdOnboard = R"({"op":"test.sd","args":{"mode":"onboard"}})";
const std::string kCameraShow = R"({"op":"test.camera","args":{"format":"rgb565","show":true,"min_luma":10,"sensor_pid":13920}})";
const std::string kCameraJpeg = R"({"op":"test.camera","args":{"format":"jpeg","show":false,"min_luma":0,"sensor_pid":0}})";
const std::string kWifi = R"({"op":"test.network","args":{"mode":"wifi","timeout_ms":1000}})";
const std::string kWeb = R"({"op":"test.network","args":{"mode":"web","timeout_ms":1000}})";
const std::string kClock = R"({"op":"test.network","args":{"mode":"clock","timeout_ms":1000}})";

struct Rig {
  DiagnosticHardware hw;
  std::unique_ptr<ai_maker::DeviceCore> core;
  uint32_t now = 0;

  void boot() {
    core = std::make_unique<ai_maker::DeviceCore>(hw);
    ++hw.boot;
    now = 0;
    core->begin();
  }
  JsonDocument call(const char* op, const std::string& args = "{}", bool owner = true) {
    JsonDocument request, arguments, reply;
    assert(!deserializeJson(arguments, args));
    request["kind"] = "request"; request["protocol_version"] = 1;
    request["request_id"] = "diagnostic"; request["session_id"] = owner ? "bench" : "";
    request["op"] = op; request["args"].set(arguments.as<JsonVariantConst>());
    std::string wire;
    serializeJson(request, wire);
    assert(!deserializeJson(reply, core->process(wire, now)));
    return reply;
  }
  JsonDocument ok(const char* op, const std::string& args = "{}", bool owner = true) {
    auto result = call(op, args, owner);
    if (result["ok"] != true) std::cerr << op << ": " << result["message"].as<std::string>() << '\n';
    assert(result["ok"] == true);
    return result;
  }
  void openMaintenance() { ok("session.open"); ok("maintenance.enter"); }
  JsonDocument save(const std::string& steps, bool loop = false, const std::string& config = R"({"schema_version":1,"servos":[]})") {
    return call("program.save", R"({"program":{"schema_version":1,"config":)" + config +
        R"(,"steps":[)" + steps + R"(]},"autostart":true,"loop":)" + (loop ? "true}" : "false}"));
  }
  void saveAndBoot(const std::string& steps, const std::string& config = R"({"schema_version":1,"servos":[]})") {
    if (!core) boot();
    openMaintenance();
    const auto result = save(steps, false, config);
    if (result["ok"] != true) std::cerr << result["message"].as<std::string>() << '\n';
    assert(result["ok"] == true);
    ok("maintenance.exit"); ok("session.close");
    boot();
  }
  void tick(unsigned iterations = 1, uint32_t dt = 10) {
    for (unsigned i = 0; i < iterations; ++i) { now += dt; core->tick(now); }
  }
  JsonDocument info() { return ok("program.info", "{}", false); }
  void outcome(const char* state, const char* detail) {
    const auto result = info();
    const auto test = result["data"]["test"];
    if (test["state"] != state || test["detail"] != detail)
      std::cerr << test["state"].as<std::string>() << " " << test["detail"].as<std::string>() << '\n';
    assert(test["state"] == state && test["detail"] == detail && result["data"]["physical_verified"] == false);
  }
};

void validation() {
  Rig rig;
  rig.boot();
  const auto device = rig.ok("device.info", "{}", false);
  assert(device["data"]["capabilities"]["standalone_hardware_tests"] == true);
  assert(device["data"]["firmware_version"] == ai_maker::kUnifiedFirmwareVersion);
  rig.openMaintenance();
  assert(rig.save(kWifi)["ok"] == true);
  const auto before = rig.hw.program_state;
  for (const auto& invalid : {kWifi + "," + kWifi,
      R"({"op":"if.digital","args":{"pin":2,"value":0},"then":[)" + kWifi + "]}",
      std::string(R"({"op":"test.network","args":{"mode":"wifi","timeout_ms":true}})"),
      kCameraShow,
      std::string(R"({"op":"test.sd","args":{"mode":"onboard","cd":1}})")})
    assert(rig.save(invalid)["code"] == "PROGRAM_INVALID");
  assert(rig.save(kWifi, true)["code"] == "PROGRAM_INVALID");
  assert(rig.hw.program_state == before);

  Rig occupied;
  occupied.hw.indicator = R"({"mode":"gpio","pin":41})";
  occupied.boot();
  occupied.openMaintenance();
  assert(occupied.save(kAudioTone)["code"] == "RESOURCE_CONFLICT");

  rig.hw.program_state.replace(rig.hw.program_state.find(R"("loop":false)"), 12, R"("loop":true)");
  rig.boot();
  assert(rig.info()["data"]["saved"] == false);
}

void audio() {
  Rig rig;
  rig.saveAndBoot(kAudioTone + "," + kWait);
  rig.tick(14);
  rig.outcome("passed", "AUDIO_TONE");
  assert(rig.info()["data"]["test"]["value"] == 1600 && rig.hw.audio_written.size() == 3200);
  assert(std::any_of(rig.hw.audio_written.begin(), rig.hw.audio_written.end(), [](uint8_t v) { return v != 0; }));
  assert(!rig.hw.audio_active && rig.hw.led[1] == 8);
  rig.tick(1, 600);
  assert(rig.info()["data"]["running"] == false && rig.hw.led[1] == 0);
  rig.outcome("passed", "AUDIO_TONE");

  rig.saveAndBoot(kAudioRecord + "," + kWait);
  rig.tick(14);
  rig.outcome("passed", "AUDIO_RECORDED");
  assert(rig.hw.audio_reads > 0 && rig.info()["data"]["test"]["value"].as<int>() > 1000);

  rig.saveAndBoot(kAudioEcho + "," + kWait);
  rig.tick(15);
  rig.outcome("passed", "AUDIO_ECHO");
  assert(rig.hw.audio_written.size() == 3200 && !rig.hw.audio_playing && !rig.hw.audio_capturing);
  assert(rig.hw.audio_written[0] == 0xf0 && rig.hw.audio_written[1] == 0xd8);

  rig.saveAndBoot(kAudioRecord);
  rig.hw.audio_read_partial = true;
  rig.tick(3);
  rig.outcome("failed", "AUDIO_READ_INCOMPLETE");
  assert(!rig.hw.audio_active);

  rig.saveAndBoot(kAudioRecord);
  rig.hw.audio_read_partial = false;
  rig.tick();
  rig.hw.audio_release_ok = false;
  rig.tick(8);
  rig.outcome("failed", "AUDIO_CLEANUP_FAILED");
  assert(rig.info()["data"]["cleanup_required"] == true);
  assert(rig.call("session.open")["code"] == "HARDWARE_ERROR");
  rig.hw.audio_release_ok = true;
  rig.ok("session.open"); rig.ok("session.close");
  assert(!rig.hw.audio_active && rig.info()["data"]["cleanup_required"] == false);

  rig.saveAndBoot(kAudioRecord);
  rig.tick();
  assert(rig.hw.audio_capturing);
  rig.ok("session.open");
  rig.outcome("failed", "TEST_INTERRUPTED");
  assert(!rig.hw.audio_active && rig.info()["data"]["running"] == false);
}

void storage() {
  Rig rig;
  rig.saveAndBoot(kSdFiles + "," + kWait);
  rig.tick(3);
  const auto info = rig.info();
  const auto details = info["data"]["test"]["detail"].as<std::string>();
  assert(info["data"]["test"]["state"] == "passed" && info["data"]["test"]["value"] == 7);
  assert(details == "SD_FILE_VERIFIED " + rig.hw.current_dir + "/program.txt");
  assert(rig.hw.files.size() == 1 && rig.hw.files.begin()->second == "sample\n" && !rig.hw.mounted);
  rig.tick(1, 10000);
  assert(rig.hw.files.size() == 1);
  rig.boot(); rig.tick(2);
  assert(rig.hw.files.size() == 2);
  rig.hw.bad_readback = true;
  rig.boot(); rig.tick(2);
  rig.outcome("failed", "SD_READBACK_MISMATCH");
  assert(!rig.hw.mounted);

  Rig onboard;
  onboard.hw.board_cam = true;
  onboard.saveAndBoot(kSdOnboard);
  onboard.tick(2);
  onboard.outcome("passed", "SD_SECTOR_READ");
  assert(onboard.hw.last_sd.bus_width == 1 && onboard.hw.last_sd.clk == 39 && onboard.hw.files.empty());
}

void camera() {
  Rig rig;
  rig.hw.board_cam = rig.hw.join_wifi = true;
  const std::string begin = R"({"op":"display.begin","args":{}})";
  rig.saveAndBoot(kWait + "," + begin + "," + kCameraShow + "," + kWait, kDisplay);
  rig.tick(10, 30);
  assert(rig.hw.dashboard_started && !rig.hw.camera_web_allowed && rig.hw.captures == 0);
  rig.tick(10, 30);
  rig.outcome("passed", "CAMERA_RGB565");
  assert(rig.info()["data"]["test"]["value"] == 255 && rig.hw.display_writes > 120);
  assert(!rig.hw.camera_held && rig.hw.camera_web_allowed);

  std::fill(rig.hw.image.begin(), rig.hw.image.end(), 0);
  rig.boot(); rig.tick(3, 300);
  rig.outcome("failed", "CAMERA_LUMA_BELOW_THRESHOLD");
  assert(rig.info()["data"]["test"]["value"] == 0 && !rig.hw.camera_held);

  rig.saveAndBoot(kCameraJpeg + "," + kWait);
  rig.tick(2);
  rig.outcome("passed", "CAMERA_JPEG");
  assert(rig.info()["data"]["test"]["value"] == 14 && !rig.hw.camera_held);
}

void network() {
  Rig rig;
  rig.saveAndBoot(kWifi + "," + kWait);
  rig.tick(2);
  assert(rig.info()["data"]["test"]["state"] == "running");
  rig.ok("session.open");
  rig.outcome("failed", "TEST_INTERRUPTED");
  rig.ok("session.close"); rig.boot();
  rig.tick(12, 100);
  rig.outcome("failed", "WIFI_TIMEOUT");

  rig.hw.join_wifi = true; rig.hw.allow_dashboard = false;
  rig.saveAndBoot(kWeb + "," + kWait);
  rig.tick(12, 100);
  rig.outcome("failed", "WEB_TIMEOUT");
  rig.hw.allow_dashboard = true;
  rig.boot(); rig.tick(6, 100);
  rig.outcome("passed", "WEB_ACTIVE");
  assert(rig.hw.dashboard_started);

  rig.saveAndBoot(kClock + "," + kWait);
  rig.tick(3, 100);
  assert(rig.hw.clock_requests == 1 && rig.info()["data"]["test"]["state"] == "running");
  rig.hw.ntp_available = true;
  rig.tick(3, 100);
  rig.outcome("passed", "CLOCK_SYNCHRONIZED");
  assert(rig.info()["data"]["test"]["value"].as<int64_t>() == 1790000000);
}
}  // namespace

int main() {
  validation();
  audio();
  storage();
  camera();
  network();
  std::cout << "PASS autonomous audio, SD, camera and network diagnostics, validation and cleanup\n";
}
