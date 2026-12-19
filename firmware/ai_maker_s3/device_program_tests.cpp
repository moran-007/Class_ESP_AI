#include "device_core.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <new>
#include <utility>

namespace ai_maker {
namespace {
constexpr int kResultBrightness = 8;
constexpr uint32_t kNetworkSampleMs = 100;

uint16_t rgb565(const uint8_t* data, size_t pixel) {
  return static_cast<uint16_t>((static_cast<uint16_t>(data[pixel * 2]) << 8) | data[pixel * 2 + 1]);
}

int meanLuma(const CameraFrame& frame) {
  const auto pixels = frame.width * frame.height;
  uint32_t total = 0;
  for (size_t i = 0; i < pixels; ++i) {
    const auto pixel = rgb565(frame.bytes, i);
    const int r = pixel >> 11, g = (pixel >> 5) & 63, b = pixel & 31;
    total += (77 * ((r << 3) | (r >> 2)) + 150 * ((g << 2) | (g >> 4)) +
        29 * ((b << 3) | (b >> 2)) + 128) >> 8;
  }
  return static_cast<int>(total / pixels);
}

bool validFrame(const CameraFrame& frame, CameraFormat requested) {
  if (!frame.bytes || !frame.size || frame.size > kMaxCameraBytes || !frame.width ||
      frame.width > 320 || !frame.height || frame.height > 320 ||
      (requested != CameraFormat::Auto && frame.format != requested)) return false;
  if (frame.format == CameraFormat::Rgb565) return frame.size == frame.width * frame.height * 2;
  return frame.format == CameraFormat::Jpeg && frame.size >= 4 &&
      frame.bytes[frame.size - 2] == 0xff && frame.bytes[frame.size - 1] == 0xd9 &&
      cameraJpegDimensionsMatch(frame, frame.width, frame.height);
}

int samplePeak(const uint8_t* pcm, size_t bytes) {
  int peak = 0;
  for (size_t i = 0; i < bytes; i += 2) {
    const int word = pcm[i] | (static_cast<int>(pcm[i + 1]) << 8);
    peak = std::max(peak, word < 32768 ? word : 65536 - word);
  }
  return peak;
}

void toneSamples(uint8_t* pcm, size_t bytes, size_t position, int frequency) {
  constexpr double kTau = 6.283185307179586;
  for (size_t i = 0; i < bytes / 2; ++i) {
    const auto phase = ((position + i) * frequency) % kAudioSampleRate;
    const auto sample = static_cast<int16_t>(8192 * std::sin(kTau * phase / kAudioSampleRate));
    const auto bits = static_cast<uint16_t>(sample);
    pcm[i * 2] = static_cast<uint8_t>(bits);
    pcm[i * 2 + 1] = static_cast<uint8_t>(bits >> 8);
  }
}

std::string sdError(const SdFileResult& result) {
  return result.error.empty() ? "SD_IO_ERROR" : result.error;
}

// The adapter exclusively creates the directory and file. A failed write
// may leave a partial test file; release/unmount never removes user entries.
std::string testSdFile(Hardware& hardware, const std::string& directory, const std::string& text,
                       std::string& path) {
  const auto expected_dir = "/ai_maker_test/" + directory;
  const auto created = hardware.sdCreateDirectory(directory);
  if (!created.ok) return sdError(created);
  if (created.path != expected_dir) return "SD_DIRECTORY_REPLY_INVALID";
  path = expected_dir + "/program.txt";
  const auto bytes = static_cast<uint32_t>(text.size()), crc = pageCrc32(text);
  const auto begin = hardware.sdUploadBegin(path, bytes, crc);
  if (!begin.ok) return sdError(begin);
  const auto write = hardware.sdUploadChunk(0, text);
  if (!write.ok) { hardware.sdUploadAbort(); return sdError(write); }
  if (write.next_offset != bytes) { hardware.sdUploadAbort(); return "SD_WRITE_INCOMPLETE"; }
  const auto commit = hardware.sdUploadCommit();
  if (!commit.ok) { hardware.sdUploadAbort(); return sdError(commit); }
  if (commit.size != bytes || commit.crc32 != crc) return "SD_WRITE_INCOMPLETE";
  const auto read = hardware.sdReadFile(path, 0, bytes);
  if (!read.ok) return sdError(read);
  if (read.offset || read.size != bytes || !read.eof || read.data != text) return "SD_READBACK_MISMATCH";
  return {};
}
}  // namespace

void DeviceCore::writeProgramTestInfo(JsonObject target) const {
  using State = ProgramTestResult::State;
  const auto state = program_test_.state;
  target["state"] = state == State::Running ? "running" : state == State::Passed ? "passed" :
      state == State::Failed ? "failed" : "idle";
  target["kind"] = program_test_.kind;
  target["detail"] = program_test_.detail;
  target["value"] = program_test_.value;
}

void DeviceCore::startProgramTest(const std::string& op, JsonObjectConst args, uint32_t now_ms) {
  program_test_.kind = op.substr(5);
  program_test_.state = ProgramTestResult::State::Running;
  const uint32_t started = hardware_.monotonicMs(), previous_seen = last_seen_ms_;
  if (op == "test.audio") startProgramAudioTest(args);
  else if (op == "test.sd") runProgramSdTest(args, now_ms);
  else if (op == "test.camera") runProgramCameraTest(args);
  else startProgramNetworkTest(args, now_ms);
  // Like a live SD or camera command, a synchronous hardware transaction
  // must not expire an otherwise healthy control session mid-transaction.
  if (!session_.empty()) last_seen_ms_ = previous_seen + (hardware_.monotonicMs() - started);
}

void DeviceCore::tickProgramTest(uint32_t now_ms) {
  if (program_test_.kind == "network") { tickProgramNetworkTest(now_ms); return; }
  tickProgramAudioTest();
}

void DeviceCore::cancelProgramTest() {
  if (program_test_.state != ProgramTestResult::State::Running) return;
  program_audio_test_ = ProgramAudioTest{};
  program_test_.state = ProgramTestResult::State::Failed;
  program_test_.detail = "TEST_INTERRUPTED";
}

void DeviceCore::finishProgramTest(bool passed, std::string detail, int64_t value) {
  program_test_.state = passed ? ProgramTestResult::State::Passed : ProgramTestResult::State::Failed;
  program_test_.detail = std::move(detail);
  program_test_.value = value;
  if (wireless_indicator_.mode == WirelessIndicatorSpec::Mode::Rgb) return;
  const std::array<int, 3> next{{passed ? 0 : kResultBrightness, passed ? kResultBrightness : 0, 0}};
  led_driver_ok_ = hardware_.writeLed(next[0], next[1], next[2]);
  if (led_driver_ok_) led_ = next;
}

std::string DeviceCore::programAudioCommand(const char* op, JsonObjectConst args) {
  JsonDocument reply;
  reply["ok"] = true;
  reply["data"].to<JsonObject>();
  dispatchAudio(op, args, reply);
  return reply["ok"] == true ? std::string{} : reply["code"].as<std::string>();
}

void DeviceCore::startProgramAudioTest(JsonObjectConst args) {
  auto& audio = program_audio_test_;
  const bool tone = args["mode"] == "tone";
  audio.phase = tone ? ProgramAudioTest::Phase::Tone : ProgramAudioTest::Phase::Capture;
  audio.samples = args["duration_ms"].as<size_t>() * (kAudioSampleRate / 1000);
  audio.frequency = args["frequency"];
  audio.min_peak = args["min_peak"];
  if (args["mode"] == "echo") {
    audio.recording.reset(new (std::nothrow) uint8_t[audio.samples * 2]);
    if (!audio.recording) { finishProgramAudioTest(false, "AUDIO_BUFFER_UNAVAILABLE"); return; }
  }
  JsonDocument config;
  for (const char* field : {"bclk", "ws", "din", "dout", "sd", "mic_channel", "volume"})
    config[field].set(args[field]);
  auto error = programAudioCommand("audio.configure", config.as<JsonObjectConst>());
  if (error.empty()) error = programAudioCommand("audio.begin", {});
  if (error.empty()) error = programAudioCommand(tone ? "audio.play.begin" : "audio.record.begin", {});
  if (!error.empty()) finishProgramAudioTest(false, std::move(error));
}

void DeviceCore::tickProgramAudioTest() {
  using Phase = ProgramAudioTest::Phase;
  auto& audio = program_audio_test_;
  std::array<uint8_t, kAudioChunkBytes> pcm;
  const auto bytes = std::min(pcm.size(), (audio.samples - audio.position) * 2);
  if (audio.phase == Phase::Capture) {
    if (hardware_.readAudio(pcm.data(), bytes) != bytes) {
      finishProgramAudioTest(false, "AUDIO_READ_INCOMPLETE", audio.peak); return;
    }
    audio.peak = std::max(audio.peak, samplePeak(pcm.data(), bytes));
    if (audio.recording) std::memcpy(audio.recording.get() + audio.position * 2, pcm.data(), bytes);
    audio_read_bytes_ += bytes;
  } else {
    const uint8_t* data = pcm.data();
    if (audio.phase == Phase::Tone) toneSamples(pcm.data(), bytes, audio.position, audio.frequency);
    else data = audio.recording.get() + audio.position * 2;
    if (hardware_.writeAudio(data, bytes) != bytes) {
      finishProgramAudioTest(false, "AUDIO_WRITE_INCOMPLETE"); return;
    }
    audio_written_bytes_ += bytes;
  }
  audio.position += bytes / 2;
  if (audio.position != audio.samples) return;
  if (audio.phase == Phase::Capture) {
    const auto error = programAudioCommand("audio.record.end", {});
    if (!error.empty()) { finishProgramAudioTest(false, error, audio.peak); return; }
    if (audio.peak < audio.min_peak) { finishProgramAudioTest(false, "AUDIO_PEAK_BELOW_THRESHOLD", audio.peak); return; }
    if (audio.recording) {
      const auto play_error = programAudioCommand("audio.play.begin", {});
      if (!play_error.empty()) { finishProgramAudioTest(false, play_error, audio.peak); return; }
      audio.phase = Phase::Replay; audio.position = 0; return;
    }
    finishProgramAudioTest(true, "AUDIO_RECORDED", audio.peak); return;
  }
  const auto error = programAudioCommand("audio.play.end", {});
  const bool tone = audio.phase == Phase::Tone;
  finishProgramAudioTest(error.empty(), error.empty() ? (tone ? "AUDIO_TONE" : "AUDIO_ECHO") : error,
                         tone ? static_cast<int64_t>(audio.samples) : audio.peak);
}

void DeviceCore::finishProgramAudioTest(bool passed, std::string detail, int64_t value) {
  const bool released = releaseAudioDevice(true);
  program_audio_test_ = ProgramAudioTest{};
  finishProgramTest(passed && released, released ? std::move(detail) : "AUDIO_CLEANUP_FAILED", value);
  if (!released) failProgram("Audio test cleanup failed");
}

void DeviceCore::runProgramSdTest(JsonObjectConst args, uint32_t now_ms) {
  const bool onboard = args["mode"] == "onboard", files = args["mode"] == "files";
  JsonDocument parameters, reply;
  if (!onboard) for (const char* field : {"clk", "cmd", "d0", "d1", "d2", "d3", "cd", "frequency_khz"})
    parameters[field].set(args[field]);
  reply["ok"] = true; reply["data"].to<JsonObject>();
  dispatchSd(onboard ? "sd.onboard.probe" : files ? "sd.mount" : "sd.probe",
             parameters.as<JsonObjectConst>(), reply);
  if (reply["ok"] != true) {
    finishProgramTest(false, reply["code"].as<std::string>()); return;
  }

  std::string detail = sd_report_.error;
  int64_t value = 0;
  if (detail.empty() && (!sd_report_.initialized || !sd_report_.read_ok || !sd_report_.cleanup_ok ||
      sd_report_.sector_size != 512 || sd_report_.filesystem_mounted != files))
    detail = "SD_PROBE_FAILED";
  bool passed = detail.empty();
  if (passed && files) {
    char directory[25];
    std::snprintf(directory, sizeof(directory), "%08lx%08lx%08lx",
        static_cast<unsigned long>(pageCrc32(hardware_.bootId())), static_cast<unsigned long>(now_ms),
        static_cast<unsigned long>(++program_sd_sequence_));
    const auto contents = args["text"].as<std::string>();
    std::string path;
    detail = testSdFile(hardware_, directory, contents, path);
    passed = detail.empty();
    if (passed) {
      detail = "SD_FILE_VERIFIED " + path;
      value = contents.size();
    }
  } else if (passed) {
    detail = "SD_SECTOR_READ";
    value = sd_report_.sector_size;
  }
  const bool released = releaseSdDevice();
  finishProgramTest(passed && released, released ? std::move(detail) : "SD_CLEANUP_FAILED", value);
  if (!released) failProgram("SD test cleanup failed");
}

bool DeviceCore::programCameraTestPending() const {
  using State = ProgramTestResult::State;
  return program_running_ && program_.test_kind == "camera" &&
      (program_test_.state == State::Idle || program_test_.state == State::Running);
}

void DeviceCore::runProgramCameraTest(JsonObjectConst args) {
  if (!cameraEnabled()) { finishProgramTest(false, "CAMERA_PROFILE_REQUIRED"); return; }
  const auto requested = args["format"] == "rgb565" ? CameraFormat::Rgb565 :
      args["format"] == "jpeg" ? CameraFormat::Jpeg : CameraFormat::Auto;
  const char* failure = hardware_.captureCamera(requested, camera_frame_);
  const auto& frame = camera_frame_;
  int64_t value = 0;
  if (!failure && !validFrame(frame, requested)) failure = "CAMERA_FRAME_INVALID";
  const auto required_pid = args["sensor_pid"].as<unsigned>();
  if (!failure && required_pid && frame.sensor_pid != required_pid) {
    failure = "CAMERA_SENSOR_MISMATCH"; value = frame.sensor_pid;
  }
  const bool rgb = frame.format == CameraFormat::Rgb565;
  if (!failure) {
    value = rgb ? meanLuma(frame) : static_cast<int64_t>(frame.size);
    if (args["show"] == true && !showProgramCameraFrame(frame)) failure = "CAMERA_DISPLAY_FAILED";
    else if (rgb && value < args["min_luma"].as<int>()) failure = "CAMERA_LUMA_BELOW_THRESHOLD";
  }
  const bool released = releaseCameraDevice();
  finishProgramTest(!failure && released, !released ? "CAMERA_CLEANUP_FAILED" :
      failure ? failure : rgb ? "CAMERA_RGB565" : "CAMERA_JPEG", value);
  if (!released) failProgram("Camera test cleanup failed");
}

bool DeviceCore::showProgramCameraFrame(const CameraFrame& frame) {
  if (!display_active_ || !display_driver_ok_) return false;
  clearProgramPage(false);
  int width = 0, height = 0;
  displaySize(effectiveDisplaySpec(), width, height);
  if (!width || !height) return false;
  // Fit the image without allocating a full converted frame. The display
  // adapter receives native uint16_t samples, while the camera owns BE bytes.
  const auto source_width = static_cast<int>(frame.width), source_height = static_cast<int>(frame.height);
  int drawn_width = std::min(width, source_width), drawn_height = std::min(height, source_height);
  if (drawn_width * source_height > drawn_height * source_width)
    drawn_width = std::max(1, drawn_height * source_width / source_height);
  else
    drawn_height = std::max(1, drawn_width * source_height / source_width);
  const int offset_x = (width - drawn_width) / 2, offset_y = (height - drawn_height) / 2;
  std::array<uint16_t, 320> row;
  display_driver_ok_ = hardware_.fillDisplay(0);
  for (int y = 0; y < drawn_height && display_driver_ok_; ++y) {
    const int base = (y * source_height / drawn_height) * source_width;
    for (int x = 0; x < drawn_width; ++x) row[x] = rgb565(frame.bytes, base + x * source_width / drawn_width);
    display_driver_ok_ = hardware_.bitmapDisplay(offset_x, offset_y + y, drawn_width, 1, row.data());
  }
  return display_driver_ok_;
}

void DeviceCore::startProgramNetworkTest(JsonObjectConst args, uint32_t now_ms) {
  using Mode = ProgramNetworkTest::Mode;
  const auto mode = args["mode"] == "web" ? Mode::Web : args["mode"] == "clock" ? Mode::Clock : Mode::Wifi;
  if (!hardware_.wifiAvailable() || wifi_saved_.ssid.empty()) {
    finishProgramTest(false, "WIFI_NOT_CONFIGURED"); return;
  }
  if (mode == Mode::Web && !dashboard_enabled_) { finishProgramTest(false, "WEB_DISABLED"); return; }
  if (mode == Mode::Clock) {
    if (!hardware_.clockAvailable() || !clock_spec_.enabled) { finishProgramTest(false, "CLOCK_DISABLED"); return; }
    if (!hardware_.requestClockSync()) { finishProgramTest(false, "CLOCK_SYNC_REJECTED"); return; }
  }
  program_network_test_ = {mode, now_ms, args["timeout_ms"].as<uint32_t>(), now_ms - kNetworkSampleMs};
}

void DeviceCore::tickProgramNetworkTest(uint32_t now_ms) {
  using Mode = ProgramNetworkTest::Mode;
  auto& test = program_network_test_;
  if (now_ms - test.sampled < kNetworkSampleMs && now_ms - test.started < test.timeout) return;
  test.sampled = now_ms;
  const bool connected = !wifi_ip_.empty() && wifi_candidate_.ssid.empty();
  if (test.mode == Mode::Wifi && connected) { finishProgramTest(true, "WIFI_CONNECTED", 1); return; }
  if (test.mode == Mode::Web && connected && dashboard_active_ && dashboard_ip_ == wifi_ip_) {
    finishProgramTest(true, "WEB_ACTIVE", 1); return;
  }
  if (test.mode == Mode::Clock && connected) {
    const auto clock = hardware_.clockStatus();
    if (clock.valid && clock.source == "ntp" && clock.connected && !clock.sync_pending && clock.epoch >= 1700000000) {
      finishProgramTest(true, "CLOCK_SYNCHRONIZED", clock.epoch); return;
    }
  }
  if (now_ms - test.started >= test.timeout)
    finishProgramTest(false, test.mode == Mode::Wifi ? "WIFI_TIMEOUT" :
        test.mode == Mode::Web ? "WEB_TIMEOUT" : "CLOCK_TIMEOUT");
}
}  // namespace ai_maker
