#include "fake_hardware.h"
#include <cassert>
#include <iostream>
#include <utility>
#include <vector>

namespace {
class UnifiedHardware : public FakeHardware {
 public:
  std::string camera, layout, access, status, address = "192.168.2.30";
  std::string dashboard_token;
  ai_maker::CameraConfig wiring;
  ai_maker::DashboardRequest request;
  bool listening = false, serving_camera = false, store_camera = true;
  uint16_t sensor_pid = 0;
  bool store_sensor = true;
  std::string camera_source;
  bool pulling = false, mirrored = false;
  uint16_t pixel = 0xf800;
  ai_maker::CameraDisplayFrame pending;
  std::array<int, 4> painted{};
  std::array<int, 4> last_rectangle{};
  std::vector<std::string> displayed_lines;
  int camera_stops = 0;
  uint32_t painted_spi_hz = 0, measured_spi_hz = 0, display_time_ms = 0;
  std::string loadCameraDisplay() override { return camera_source; }
  bool saveCameraDisplay(const std::string& value) override {
    camera_source = value; return true;
  }
  bool startCameraDisplay(const std::string& host, ai_maker::CameraFormat format, int w, int h, bool mirror_x) override {
    assert(host == "192.168.2.99" && format == ai_maker::CameraFormat::Jpeg && w == 320 &&
           (h == 240 || h == 200));
    pulling = true;
    mirrored = mirror_x;
    return true;
  }
  void stopCameraDisplay() override { pulling = false; ++camera_stops; }
  ai_maker::CameraDisplayFrame takeCameraDisplayFrame() override { return std::exchange(pending, {}); }
  uint32_t monotonicMs() const override { return display_time_ms; }
  bool videoDisplay(int x, int y, int w, int h, uint16_t* pixels, uint32_t spi_hz) override {
    assert(display_active && pixels == &pixel);
    painted = {x, y, w, h};
    painted_spi_hz = spi_hz;
    display_time_ms += 103;
    return true;
  }
  bool rectDisplay(int x, int y, int w, int h, uint16_t color, bool filled) override {
    last_rectangle = {x, y, w, h};
    return FakeHardware::rectDisplay(x, y, w, h, color, filled);
  }
  bool textDisplay(int x, int y, const std::string& text, uint16_t color) override {
    displayed_lines.push_back(text);
    return FakeHardware::textDisplay(x, y, text, color);
  }
  bool benchmarkDisplaySpi(uint32_t spi_hz, ai_maker::DisplaySpiBenchmark& result) override {
    assert(display_active);
    measured_spi_hz = spi_hz;
    result = {6, 624000, 13333333};
    return true;
  }

  bool wifiAvailable() const override { return true; }
  bool sdAvailable() const override { return true; }
  bool loadWifi(std::string& value) override {
    value = R"({"ssid":"native-test","password":"fixture-test"})";
    return true;
  }
  bool startWifi(const std::string&, const std::string&) override { return true; }
  bool stopWifi() override { return true; }
  std::string wifiIp(const std::string&) override { return address; }
  std::string loadCameraConfig() override { return camera; }
  bool saveCameraConfig(const std::string& value) override {
    if (!store_camera) return false;
    camera = value; return true;
  }
  uint16_t loadCameraSensorPid() override { return sensor_pid; }
  bool saveCameraSensorPid(uint16_t value) override {
    if (!store_sensor) return false;
    sensor_pid = value;
    return true;
  }
  void applyCameraConfig(const ai_maker::CameraConfig& value) override { wiring = value; }
  std::string loadDashboard() override { return layout; }
  bool saveDashboard(const std::string& value) override { layout = value; return true; }
  std::string loadDashboardAccess() override { return access; }
  bool saveDashboardAccess(const std::string& value) override { access = value; return true; }
  const char* startDashboard(const std::string& ip) override {
    assert(ip == address); listening = true; return nullptr;
  }
  bool stopDashboard() override { listening = false; return true; }
  void enableDashboardCamera(bool value) override { serving_camera = value; }
  void publishDashboard(const std::string& value, const std::string&, const std::string& token) override {
    status = value;
    dashboard_token = token;
  }
  ai_maker::DashboardRequest readDashboardRequest() override { return std::exchange(request, {}); }
};

JsonDocument call(ai_maker::DeviceCore& core, uint32_t now, const char* op, const char* args = "{}") {
  JsonDocument request, input, response;
  assert(!deserializeJson(input, args));
  request["kind"] = "request"; request["protocol_version"] = 1;
  request["request_id"] = "unified-test"; request["session_id"] = "usb-test";
  request["op"] = op;
  request["args"].set(input.as<JsonVariantConst>());
  std::string line;
  serializeJson(request, line);
  assert(!deserializeJson(response, core.process(line, now)));
  return response;
}
}  // namespace

int main() {
  uint8_t preview_header[] = {
    0xff, 0xd8, 0xff, 0xc0, 0, 17, 8, 0, 240, 1, 64, 3, 1, 0x21, 0, 2, 0x11, 1, 3, 0x11, 1,
    0xff, 0xe0, 0, 3, 0,
    0xff, 0xda, 0, 12, 3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0, 0x42, 0xff, 0xd9
  };
  assert(ai_maker::cameraPreviewJpegValid(preview_header, sizeof(preview_header)));
  preview_header[24] = 0xff;
  assert(!ai_maker::cameraPreviewJpegValid(preview_header, sizeof(preview_header)));
  preview_header[24] = 3;
  preview_header[22] = 0xff;
  assert(!ai_maker::cameraPreviewJpegValid(preview_header, sizeof(preview_header)));
  preview_header[22] = 0xdd;
  assert(!ai_maker::cameraPreviewJpegValid(preview_header, sizeof(preview_header)));
  const auto jpeg_stream = ai_maker::cameraStreamMode("");
  const auto raw_stream = ai_maker::cameraStreamMode("format=rgb565");
  const auto high_stream = ai_maker::cameraStreamMode("format=rgb565&size=320x240");
  assert(jpeg_stream && jpeg_stream->format == ai_maker::CameraFormat::Jpeg &&
         jpeg_stream->width() == 320 && jpeg_stream->height() == 240);
  assert(raw_stream && raw_stream->format == ai_maker::CameraFormat::Rgb565 &&
         raw_stream->width() == 160 && raw_stream->height() == 120 &&
         ai_maker::cameraStreamMode("format=rgb565&size=160x120") == raw_stream);
  assert(high_stream && high_stream->width() == 320 && high_stream->height() == 240 &&
         !(*high_stream == *jpeg_stream) && !(*high_stream == *raw_stream));
  assert(!ai_maker::cameraStreamMode("format=rgb565&size=640x480") &&
         !ai_maker::cameraStreamMode("format=rgb565&size=320x240&fps=30"));
  const auto* max_photo = ai_maker::cameraPhotoSize("size=1600x1200");
  assert(max_photo && max_photo->width * max_photo->height == 1920000);
  assert(!ai_maker::cameraPhotoSize("size=4800x3600") &&
         !ai_maker::cameraPhotoSize("size=1600x1200&size=320x240") &&
         !ai_maker::cameraPhotoSize(""));
  const uint8_t probe[] = {0, 0};
  ai_maker::CameraFrame sample{probe, 3840000, 1600, 1200, ai_maker::CameraFormat::Rgb565};
  assert(ai_maker::cameraPhotoMatches(*max_photo, sample));
  --sample.size;
  assert(!ai_maker::cameraPhotoMatches(*max_photo, sample));
  sample.size = 3840000;
  sample.format = ai_maker::CameraFormat::Jpeg;
  assert(!ai_maker::cameraPhotoMatches(*max_photo, sample));
  assert(!ai_maker::cameraPhotoSize("size=2048x1536"));
  const auto* max_jpeg = ai_maker::cameraPhotoSize("size=2048x1536", ai_maker::CameraFormat::Jpeg);
  assert(max_jpeg && max_jpeg->width == 2048 && max_jpeg->height == 1536);
  uint8_t jpeg_header[] = {0xff, 0xd8, 0xff, 0xe0, 0, 4, 0, 0,
                           0xff, 0xc0, 0, 11, 8, 6, 0, 8, 0, 1, 1, 0x11, 0, 0xff, 0xd9};
  sample = {jpeg_header, sizeof(jpeg_header), 2048, 1536, ai_maker::CameraFormat::Jpeg};
  assert(ai_maker::cameraPhotoMatches(*max_jpeg, sample, ai_maker::CameraFormat::Jpeg));
  jpeg_header[16] = 1;
  assert(!ai_maker::cameraPhotoMatches(*max_jpeg, sample, ai_maker::CameraFormat::Jpeg));
  jpeg_header[16] = 0;
  sample.size = 13;
  assert(!ai_maker::cameraPhotoMatches(*max_jpeg, sample, ai_maker::CameraFormat::Jpeg));
  sample.size = sizeof(jpeg_header);
  --sample.width;
  assert(!ai_maker::cameraPhotoMatches(*max_jpeg, sample, ai_maker::CameraFormat::Jpeg));
  ++sample.width;
  sample.size = ai_maker::kMaxCameraJpegPhotoBytes + 1;
  assert(!ai_maker::cameraPhotoMatches(*max_jpeg, sample, ai_maker::CameraFormat::Jpeg));
  // Both HTTP sizes must preserve RGB565 byte order and the whole field of view.
  std::vector<uint8_t> full(ai_maker::kCameraQvgaWidth * ai_maker::kCameraQvgaHeight * 2);
  std::vector<uint8_t> small(ai_maker::kCameraPreviewRgb565Bytes);
  for (size_t y = 0; y < ai_maker::kCameraQvgaHeight; ++y) {
    for (size_t x = 0; x < ai_maker::kCameraQvgaWidth; ++x) {
      const size_t offset = (y * ai_maker::kCameraQvgaWidth + x) * 2;
      full[offset] = static_cast<uint8_t>(y);
      full[offset + 1] = static_cast<uint8_t>(x);
    }
  }
  ai_maker::CameraFrame frame{full.data(), full.size(), ai_maker::kCameraQvgaWidth,
      ai_maker::kCameraQvgaHeight, ai_maker::CameraFormat::Rgb565, 0x2145};
  assert(ai_maker::reduceCameraPreview(frame, small.data()));
  assert(frame.bytes == small.data() && frame.size == small.size() && frame.width == 160 && frame.height == 120);
  for (size_t y = 0; y < frame.height; ++y) {
    for (size_t x = 0; x < frame.width; ++x) {
      assert(frame.bytes[2 * (y * frame.width + x)] == static_cast<uint8_t>(2 * y));
      assert(frame.bytes[2 * (y * frame.width + x) + 1] == static_cast<uint8_t>(2 * x));
    }
  }
  assert(!ai_maker::reduceCameraPreview(frame, small.data()));
  ai_maker::CameraFrame in_place{full.data(), full.size(), ai_maker::kCameraQvgaWidth,
      ai_maker::kCameraQvgaHeight, ai_maker::CameraFormat::Rgb565, 0x2145};
  assert(ai_maker::reduceCameraPreview(in_place, full.data()));
  for (size_t i = 0; i < small.size(); ++i) assert(small[i] == full[i]);
  UnifiedHardware bus_hardware;
  ai_maker::DeviceCore bus(bus_hardware);
  bus.begin();
  assert(call(bus, 0, "session.open")["ok"] == true);
  constexpr auto i2c = R"({"sda":4,"scl":5,"frequency":100000})";
  constexpr auto cam = R"({"profile":"n16r8-cam"})";
  assert(call(bus, 1, "i2c.setup", i2c)["ok"] == true);
  bus_hardware.peripheral_stop_ok = false;
  assert(call(bus, 2, "maintenance.enter")["code"] == "HARDWARE_ERROR");
  assert(call(bus, 3, "camera.config.set", cam)["code"] == "RESOURCE_CONFLICT");
  bus_hardware.peripheral_stop_ok = true;
  assert(call(bus, 4, "i2c.release")["ok"] == true);
  assert(call(bus, 5, "camera.config.set", cam)["ok"] == true);
  assert(call(bus, 6, "maintenance.exit")["ok"] == true);
  assert(call(bus, 7, "i2c.setup", i2c)["code"] == "RESOURCE_CONFLICT");

  UnifiedHardware hardware;
  ai_maker::DeviceCore core(hardware);
  core.begin();
  core.tick(100);
  assert(call(core, 200, "web.status")["data"]["active"] == true);
  assert(hardware.listening && !hardware.serving_camera);
  assert(hardware.status.find("camera_preview_default") == std::string::npos);
  assert(call(core, 201, "camera.config.get")["data"]["profile"] == "none");
  assert(call(core, 201, "camera.sensor.get")["data"]["model"] == "auto");
  assert(call(core, 201, "camera.sensor.set", R"({"model":"ov3660"})")["code"] == "SESSION_REQUIRED");
  assert(call(core, 202, "device.info")["data"]["capabilities"]["camera_config"] == true);
  assert(call(core, 202, "device.info")["data"]["capabilities"]["camera_sensor_config"] == true);
  assert(call(core, 203, "web.configure", R"({"enabled":true})")["code"] == "SESSION_REQUIRED");
  assert(call(core, 204, "session.open")["ok"] == true);
  assert(call(core, 205, "camera.config.set", R"({"profile":"n16r8-cam"})")["code"] == "MAINTENANCE_REQUIRED");
  assert(call(core, 205, "camera.sensor.set", R"({"model":"ov3660"})")["code"] == "MAINTENANCE_REQUIRED");
  assert(call(core, 206, "maintenance.enter")["ok"] == true);
  assert(call(core, 207, "camera.config.set", R"({"profile":"external","pins":{"xclk":48}})")["code"] == "INVALID_ARGUMENT");
  hardware.store_camera = false;
  assert(call(core, 208, "camera.config.set", R"({"profile":"external"})")["code"] == "STORAGE_ERROR");
  assert(call(core, 209, "camera.config.get")["data"]["profile"] == "none");
  hardware.store_camera = true;
  const auto camera = call(core, 210, "camera.config.set", R"({"profile":"n16r8-cam"})");
  assert(camera["data"]["pins"]["xclk"] == 15 && hardware.wiring.pins[ai_maker::D7] == 16);
  const auto saved_wiring = hardware.camera;
  assert(call(core, 210, "camera.sensor.set", R"({"model":"ov3360"})")["code"] == "INVALID_ARGUMENT");
  hardware.store_sensor = false;
  assert(call(core, 210, "camera.sensor.set", R"({"model":"ov3660"})")["code"] == "STORAGE_ERROR");
  assert(hardware.wiring.expected_sensor_pid == 0 && hardware.sensor_pid == 0);
  hardware.store_sensor = true;
  assert(call(core, 210, "camera.sensor.set", R"({"model":"ov3660"})")["data"]["model"] == "ov3660");
  assert(hardware.wiring.expected_sensor_pid == ai_maker::kOv3660Pid && hardware.camera == saved_wiring);
  assert(call(core, 211, "device.info")["data"]["capabilities"]["sd_onboard"] == true);
  assert(call(core, 212, "web.configure", R"({"enabled":true,"token":"local-fixture-token"})")["data"]["editable"] == true);
  assert(call(core, 213, "maintenance.exit")["ok"] == true);
  assert(call(core, 214, "session.close")["ok"] == true);
  core.tick(500);
  assert(hardware.listening && hardware.serving_camera && hardware.dashboard_token == "local-fixture-token");
  JsonDocument dashboard_status;
  assert(!deserializeJson(dashboard_status, hardware.status));
  assert(dashboard_status["camera_preview_default"] == "jpeg");
  assert(dashboard_status["camera_jpeg_photo_max"] == "2048x1536");
  assert(dashboard_status["firmware"] == ai_maker::kUnifiedFirmwareVersion);
  hardware.request = {ai_maker::DashboardAction::Save, R"({"title":"Local","widgets":[{"type":"camera","label":"Preview"}]})",
      "invalid-token"};
  core.tick(501);
  assert(hardware.layout.empty());
  hardware.request = {ai_maker::DashboardAction::Save, R"({"title":"Local","widgets":[{"type":"camera","label":"Preview"}]})",
      "local-fixture-token"};
  core.tick(502);
  assert(call(core, 503, "web.dashboard.get")["data"]["title"] == "Local");
  assert(hardware.status.find("DASHBOARD_SAVED") != std::string::npos);

  ai_maker::DeviceCore reboot(hardware);
  reboot.begin();
  assert(call(reboot, 100, "camera.config.get")["data"]["profile"] == "n16r8-cam");
  assert(call(reboot, 100, "camera.sensor.get")["data"]["model"] == "ov3660");
  assert(hardware.wiring.expected_sensor_pid == ai_maker::kOv3660Pid);
  assert(call(reboot, 200, "web.dashboard.get")["data"]["title"] == "Local");
  assert(call(reboot, 201, "session.open")["ok"] == true);
  assert(hardware.listening && !hardware.serving_camera);
  assert(call(reboot, 202, "gpio.setup", R"({"pin":4,"mode":"output"})")["code"] == "PIN_RESERVED");
  assert(call(reboot, 203, "maintenance.enter")["ok"] == true);
  assert(call(reboot, 204, "camera.config.set", R"({"profile":"none"})")["ok"] == true);
  assert(call(reboot, 204, "camera.sensor.get")["data"]["model"] == "ov3660");
  assert(call(reboot, 204, "camera.sensor.set", R"({"model":"auto"})")["data"]["model"] == "auto");
  assert(hardware.wiring.expected_sensor_pid == 0 && hardware.sensor_pid == 0);
  assert(call(reboot, 205, "maintenance.exit")["ok"] == true);
  assert(call(reboot, 206, "gpio.setup", R"({"pin":4,"mode":"output"})")["ok"] == true);
  assert(call(reboot, 207, "session.close")["ok"] == true);
  hardware.address.clear();
  reboot.tick(450);
  assert(!hardware.listening);
  UnifiedHardware automatic;
  automatic.camera = R"({"profile":"n16r8-cam"})";
  ai_maker::DeviceCore auto_camera(automatic);
  auto_camera.begin();
  auto_camera.tick(100);
  auto_camera.tick(200);
  assert(!deserializeJson(dashboard_status, automatic.status));
  assert(dashboard_status["camera_preview_default"] == "rgb565");
  assert(dashboard_status["camera_jpeg_photo_max"].isNull());
  UnifiedHardware imported;
  imported.camera = R"({"profile":"n16r8-cam"})";
  imported.state = R"({"state_version":1,"maintenance":false,"revision":1,"config":{"schema_version":1,"servos":[{"name":"arm","pin":4,"min_angle":30,"max_angle":150,"min_pulse_us":500,"max_pulse_us":2500}]}})";
  ai_maker::DeviceCore downgrade(imported);
  downgrade.begin();
  const auto profile = call(downgrade, 100, "camera.config.get");
  assert(profile["data"]["profile"] == "none");
  assert(profile["data"]["error"].as<std::string>().find("RESOURCE_CONFLICT") != std::string::npos);
  assert(call(downgrade, 101, "device.status")["data"]["storage_fault"] == false);
  assert(call(downgrade, 102, "config.get")["data"]["config"]["servos"][0]["pin"] == 4);
  UnifiedHardware program_board;
  program_board.access = R"({"enabled":true,"token":"local-fixture-token"})";
  program_board.program_state = R"({"storage_version":1,"enabled":false,"loop":false,"program":{"schema_version":1,"config":{"schema_version":1,"servos":[]},"steps":[{"op":"wait","args":{"ms":1000}}]}})";
  ai_maker::DeviceCore automation(program_board);
  automation.begin();
  automation.tick(100);
  automation.tick(200);
  assert(call(automation, 201, "program.info")["data"]["saved"] == true);
  program_board.request = {ai_maker::DashboardAction::Start, "", "local-fixture-token"};
  automation.tick(203);
  assert(call(automation, 204, "program.info")["data"]["running"] == true);
  program_board.request = {ai_maker::DashboardAction::Stop, "", "local-fixture-token"};
  automation.tick(205);
  assert(call(automation, 206, "program.info")["data"]["running"] == false);
  UnifiedHardware receiver;
  receiver.state = R"({"state_version":1,"maintenance":false,"revision":1,"config":{"schema_version":1,"servos":[],"display":{"panel":"st7789_240x320","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":3,"invert":true,"brightness":60}}})";
  receiver.program_state = R"({"storage_version":1,"enabled":true,"loop":false,"program":{"schema_version":1,"config":{"schema_version":1,"servos":[]},"steps":[{"op":"wait","args":{"ms":1000}}]}})";
  const auto old_program = receiver.program_state;
  const auto old_mapping = receiver.state;
  receiver.camera_source = R"({"host":"192.168.2.99","format":"jpeg"})";
  ai_maker::DeviceCore configure_receiver(receiver);
  configure_receiver.begin();
  const auto legacy_viewer = call(configure_receiver, 99, "camera.display.status");
  assert(legacy_viewer["data"]["host"] == "192.168.2.99" && legacy_viewer["data"]["mirror_x"] == false);
  assert(legacy_viewer["data"]["spi_hz"] == ai_maker::kTftSpiHz);
  assert(call(configure_receiver, 100, "session.open")["ok"] == true);
  assert(call(configure_receiver, 101, "camera.display.set", R"({"host":"http://192.168.2.99","format":"jpeg"})")["code"] == "INVALID_ARGUMENT");
  assert(call(configure_receiver, 102, "camera.display.set", R"({"host":"192.168.2.99","format":"jpeg","mirror_x":1})")["code"] == "INVALID_ARGUMENT");
  assert(call(configure_receiver, 103, "camera.display.set", R"({"host":"192.168.2.99","format":"jpeg","spi_hz":16000000})")["code"] == "INVALID_ARGUMENT");
  assert(call(configure_receiver, 104, "camera.display.set", R"({"host":"192.168.2.99","format":"jpeg","mirror_x":true,"spi_hz":12000000})")["data"]["state"] == "paused");
  const auto receiver_config = call(configure_receiver, 105, "camera.display.set", R"({"host":"192.168.2.99","format":"jpeg"})");
  assert(receiver_config["data"]["mirror_x"] == true && receiver_config["data"]["spi_hz"] == ai_maker::kTftFastSpiHz);
  assert(!receiver.pulling);
  assert(call(configure_receiver, 106, "display.begin")["ok"] == true);
  const auto benchmark = call(configure_receiver, 107, "display.benchmark_spi", R"({"spi_hz":15000000})");
  assert(benchmark["data"]["frames"] == 6 && benchmark["data"]["write_us"] == 624000);
  assert(benchmark["data"]["width"] == 320 && benchmark["data"]["height"] == 240);
  assert(benchmark["data"]["actual_spi_hz"] == 13333333);
  assert(benchmark["data"]["physical_verified"] == false && receiver.measured_spi_hz == ai_maker::kTft15MhzSpiHz);
  assert(!ai_maker::supportedTftSpiHz(ai_maker::kTft15MhzSpiHz, "st7735s_128x160"));
  const auto faster_receiver = call(configure_receiver, 108, "camera.display.set",
                                   R"({"host":"192.168.2.99","format":"jpeg","spi_hz":15000000})");
  assert(faster_receiver["data"]["spi_hz"] == ai_maker::kTft15MhzSpiHz);
  assert(call(configure_receiver, 109, "session.close")["ok"] == true);
  assert(receiver.state == old_mapping && receiver.program_state == old_program);

  ai_maker::DeviceCore receiver_reboot(receiver);
  receiver_reboot.begin();
  receiver_reboot.tick(299);
  receiver_reboot.tick(300);
  assert(receiver.pulling && receiver.display_active && receiver.mirrored);
  assert(call(receiver_reboot, 301, "program.info")["data"]["running"] == false);
  receiver.pending = {&receiver.pixel, 160, 120, 123};
  receiver_reboot.tick(302);
  const std::array<int, 4> centered{80, 60, 160, 120};
  assert(receiver.painted == centered && receiver.painted_spi_hz == ai_maker::kTft15MhzSpiHz);
  auto displayed = call(receiver_reboot, 303, "camera.display.status");
  assert(displayed["data"]["drawn"] == 1 && displayed["data"]["last_crc32"] == 123);
  assert(displayed["data"]["draw_total_ms"] == 103 && displayed["data"]["spi_hz"] == ai_maker::kTft15MhzSpiHz);
  assert(displayed["data"]["state"] == "streaming" && displayed["data"]["physical_verified"] == false &&
         displayed["data"]["mirror_x"] == true);
  assert(call(receiver_reboot, 304, "session.open")["ok"] == true);
  assert(!receiver.pulling && !receiver.display_active);
  const auto saved_source = receiver.camera_source;
  assert(call(receiver_reboot, 305, "camera.display.overlay", R"({"lines":["red",""]})")["code"] == "RESOURCE_CONFLICT");
  assert(call(receiver_reboot, 306, "camera.display.live", R"({"host":"127.0.0.1"})")["code"] == "INVALID_ARGUMENT");
  auto live = call(receiver_reboot, 307, "camera.display.live", R"({"host":"192.168.2.99"})");
  assert(live["data"]["state"] == "queued" && live["data"]["video_height"] == 200);
  assert(call(receiver_reboot, 308, "program.start")["code"] == "RESOURCE_CONFLICT");
  assert(call(receiver_reboot, 309, "display.release")["code"] == "RESOURCE_CONFLICT");
  assert(call(receiver_reboot, 310, "camera.display.overlay", R"({"lines":["bad\nline",""]})")["code"] == "INVALID_ARGUMENT");
  const auto blank_footer_count = call(receiver_reboot, 311, "camera.display.status")["data"]["overlay_drawn"].as<int>();
  assert(call(receiver_reboot, 311, "camera.display.overlay", R"({"lines":["Open palm","Red"]})")["data"]["state"] == "queued");
  receiver.pending = {&receiver.pixel, 266, 199, 234};
  receiver_reboot.tick(312);
  const std::array<int, 4> live_picture{27, 0, 266, 199};
  const std::array<int, 4> footer{0, 200, 320, 40};
  assert(receiver.painted == live_picture && receiver.last_rectangle == footer);
  assert(receiver.displayed_lines == std::vector<std::string>({"Open palm", "Red"}));
  auto live_status = call(receiver_reboot, 313, "camera.display.status");
  assert(live_status["data"]["live"] == true && live_status["data"]["drawn"] == 1 &&
         live_status["data"]["overlay_drawn"] == blank_footer_count + 1 && live_status["data"]["last_crc32"] == 234);
  assert(call(receiver_reboot, 1000, "camera.display.overlay", R"({"lines":["Open palm","Red"]})")["ok"] == true);
  receiver_reboot.tick(1001);
  assert(call(receiver_reboot, 1002, "camera.display.status")["data"]["overlay_drawn"] == blank_footer_count + 1);
  receiver_reboot.tick(2500);
  live_status = call(receiver_reboot, 2501, "camera.display.status");
  assert(live_status["data"]["overlay_drawn"] == blank_footer_count + 2 && live_status["data"]["width"] == 0);
  assert(receiver.displayed_lines.size() == 2 && receiver.camera_source == saved_source);
  const int stops = receiver.camera_stops;
  receiver_reboot.tick(10000);
  assert(receiver.camera_stops == stops + 1 &&
         call(receiver_reboot, 10000, "camera.display.status")["data"]["live"] == false);
  assert(call(receiver_reboot, 10001, "camera.display.overlay", R"({"lines":["",""]})")["code"] == "SESSION_REQUIRED");
  assert(call(receiver_reboot, 10002, "session.open")["ok"] == true);
  assert(call(receiver_reboot, 10003, "camera.display.set", R"({"host":"","format":"jpeg"})")["ok"] == true);
  assert(call(receiver_reboot, 10004, "session.close")["ok"] == true);
  ai_maker::DeviceCore old_mode(receiver);
  old_mode.begin();
  old_mode.tick(400);
  assert(call(old_mode, 401, "program.info")["data"]["running"] == true);
  assert(!receiver.pulling && receiver.state == old_mapping && receiver.program_state == old_program);
  std::cout << "PASS unified profiles, camera display, dashboard, persistence and Wi-Fi lifecycle\n";
}
