#pragma once

#include <ArduinoJson.h>
#include <array>
#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include "page_model.h"
#include "audio_types.h"
#include "sd_types.h"
#include "sd_file_types.h"
#include "program_model.h"
#include "camera_types.h"
#include "camera_display.h"
#include "web_dashboard.h"
#include "voice_assistant_types.h"
#include "peripheral_types.h"
#include "motion_types.h"

namespace ai_maker {

inline constexpr char kUnifiedFirmwareVersion[] = "0.12.0-dev.21";
constexpr uint32_t kLeaseMs = 6000;
constexpr uint32_t kMinOutputTimeoutMs = 50;
constexpr size_t kMaxLine = 4096;
constexpr size_t kMaxStateBytes = 4096;
constexpr size_t kMaxServos = 4;
constexpr int kDefaultPwmHz = 1000;
constexpr int kServoPwmHz = 50;
constexpr int kLegacyPwmResolution = 14;
constexpr size_t kBacklightPwmChannel = 3;
#ifndef AI_MAKER_RGB_PIN
#define AI_MAKER_RGB_PIN 48
#endif
constexpr int kBuiltinRgbPin = AI_MAKER_RGB_PIN;
static_assert(kBuiltinRgbPin == 38 || kBuiltinRgbPin == 48, "Select a verified RGB board variant");
enum class PinMode { Unset, Input, InputPullup, InputPulldown, Output, Pwm, OutputOpenDrain };
enum class AdcAttenuation { Db0, Db2_5, Db6, Db12 };
enum class AdcResult { Ok, Failed, CalibrationUnavailable };
constexpr size_t kMaxAdcSamples = 64;
constexpr size_t kGpioEdgeCapacity = 8;

struct PwmTiming {
  int frequency_hz = 0;
  int resolution_bits = 0;
};

struct ServoSpec {
  std::string name;
  int pin = -1;
  int min_angle = 30;
  int max_angle = 150;
  int min_pulse_us = 500;
  int max_pulse_us = 2500;
  int angle = -1;
  bool active = false;
};

struct DisplaySpec {
  bool enabled = false;
  std::string panel = "st7789_240x320";
  int sck = 4, mosi = 5, cs = 15, dc = 7, rst = 6;
  int backlight = -1;
  int rotation = 1;
  bool invert = true;
  int brightness = 60;
};

struct ClockSpec {
  bool enabled = false;
  int timezone_minutes = 480;
  std::string server = "ntp.aliyun.com";
};

struct ClockSnapshot {
  bool valid = false, connected = false, sync_pending = false;
  std::string source = "none", local;
  int64_t epoch = 0;
  uint64_t uptime_ms = 0;
};

class Hardware {
 public:
  virtual ~Hardware() = default;
  virtual std::string bootId() const = 0;
  virtual std::string loadState() = 0;
  virtual bool saveState(const std::string& state) = 0;
  virtual std::string loadProgramState() { return ""; }
  virtual bool saveProgramState(const std::string&) { return false; }
  virtual std::string loadPageSlot(int) { return ""; }
  virtual bool savePageSlot(int, const std::string&) { return false; }
  virtual bool erasePageSlot(int) { return false; }
  virtual bool configurePin(int pin, PinMode mode, int initial = 0) = 0;
  virtual void releasePin(int pin) = 0;
  virtual bool writeDigital(int pin, int value) = 0;
  virtual int readDigital(int pin) = 0;
  virtual int measureEcho(int trigger_pin, int echo_pin, int timeout_us) = 0;
  virtual int measurePulse(int, int, int) { return -1; }
  virtual int readAdc(int pin) = 0;
  virtual AdcResult readAdcSamples(int, AdcAttenuation, bool, int*, size_t) { return AdcResult::Failed; }
  virtual bool configurePwm(int pin, int frequency_hz, PwmTiming& timing) = 0;
  virtual bool writePwm(int pin, double duty, int resolution_bits) = 0;
  virtual int backlightChannelPwmPin() const = 0;
  virtual bool writeServo(int pin, int pulse_us) = 0;
  virtual bool motionAvailable() const { return false; }
  virtual bool configureMotionPwm(int pin, int frequency_hz, PwmTiming& timing) {
    return configurePwm(pin, frequency_hz, timing);
  }
  virtual bool releaseMotionPin(int pin) {
    releasePin(pin);
    return configurePin(pin, PinMode::Input, 0);
  }
  virtual bool cutMotionPwm(int) { return false; }
  virtual bool startStepper(const StepperSpec&) { return false; }
  virtual bool moveStepper(int) { return false; }
  virtual bool stopStepper() { return false; }
  virtual bool releaseStepper() { return false; }
  virtual StepperStatus stepperStatus() { return {}; }
  virtual void waitEscIdleFrames() {}
  virtual bool peripheralsAvailable() const { return false; }
  virtual bool startPeripheral(PeripheralKind, const PeripheralSpec&) { return false; }
  virtual bool stopPeripheral(PeripheralKind, const PeripheralSpec&) { return false; }
  virtual TransferResult transferPeripheral(PeripheralKind, const PeripheralSpec&, const PeripheralTransfer&, std::string&) {
    return TransferResult::Failed;
  }
  virtual bool readEncoder(int&) { return false; }
  virtual bool clearEncoder() { return false; }
  virtual void pollIrReceiver() {}
  virtual bool readIrFrame(IrFrame&) { return false; }
  virtual bool writeLed(int, int, int) { return false; }
  virtual bool beginDisplay(const DisplaySpec&) { return false; }
  virtual bool fillDisplay(uint16_t) { return false; }
  virtual bool textDisplay(int, int, const std::string&, uint16_t) { return false; }
  virtual bool rectDisplay(int, int, int, int, uint16_t, bool) { return false; }
  virtual bool lineDisplay(int, int, int, int, uint16_t) { return false; }
  virtual bool bitmapDisplay(int, int, int, int, const uint16_t*) { return false; }
  virtual bool videoDisplay(int, int, int, int, uint16_t*, uint32_t) { return false; }
  virtual bool benchmarkDisplaySpi(uint32_t, DisplaySpiBenchmark&) { return false; }
  virtual bool brightnessDisplay(int) { return false; }
  virtual bool rotationDisplay(int) { return false; }
  virtual bool releaseDisplay() { return true; }
  virtual bool beginAudio(const AudioSpec&) { return false; }
  virtual bool startAudioCapture() { return false; }
  virtual size_t readAudio(uint8_t*, size_t) { return 0; }
  virtual bool startAudioPlayback() { return false; }
  virtual size_t writeAudio(const uint8_t*, size_t) { return 0; }
  virtual bool finishAudioPlayback() { return false; }
  virtual bool stopAudioIO() { return true; }
  virtual bool releaseAudio() { return true; }
  virtual bool sdAvailable() const { return false; }
  virtual const char* captureCamera(CameraFormat, CameraFrame&) { return "UNSUPPORTED_CAPABILITY"; }
  virtual bool releaseCamera() { return true; }
  virtual const char* startCameraWifi(CameraFormat, std::string&, uint16_t&) { return "UNSUPPORTED_CAPABILITY"; }
  virtual bool stopCameraWifi() { return true; }
  virtual bool loadCameraWebEnabled() { return true; }
  virtual bool saveCameraWebEnabled(bool) { return false; }
  virtual const char* startCameraWeb(const std::string&) { return "UNSUPPORTED_CAPABILITY"; }
  virtual bool cameraWebReceiving(uint32_t) const { return false; }
  virtual std::string loadCameraConfig() { return {}; }
  virtual bool saveCameraConfig(const std::string&) { return false; }
  virtual uint16_t loadCameraSensorPid() { return 0; }
  virtual bool saveCameraSensorPid(uint16_t) { return false; }
  virtual void applyCameraConfig(const CameraConfig&) {}
  virtual std::string loadCameraDisplay() { return {}; }
  virtual bool saveCameraDisplay(const std::string&) { return false; }
  virtual bool startCameraDisplay(const std::string&, CameraFormat, int, int, bool) { return false; }
  virtual void stopCameraDisplay() {}
  virtual CameraDisplayFrame takeCameraDisplayFrame() { return {}; }
  virtual void returnCameraDisplayFrame() {}
  virtual CameraDisplayFeed cameraDisplayFeed() const { return {}; }
  virtual bool loadVoiceAssistant(std::string&) { return false; }
  virtual bool saveVoiceAssistant(const std::string&) { return false; }
  virtual VoicePcm allocateVoicePcm(size_t) { return {}; }
  virtual bool startVoiceDialogue(const StandaloneVoiceConfig&, VoicePcm) { return false; }
  virtual VoiceGatewayResult takeVoiceDialogue() { return {}; }
  virtual void cancelVoiceDialogue() {}
  virtual std::string loadDashboard() { return {}; }
  virtual bool saveDashboard(const std::string&) { return false; }
  virtual std::string loadDashboardAccess() { return {}; }
  virtual bool saveDashboardAccess(const std::string&) { return false; }
  virtual const char* startDashboard(const std::string&) { return "UNSUPPORTED_CAPABILITY"; }
  virtual bool stopDashboard() { return true; }
  virtual void enableDashboardCamera(bool) {}
  virtual void publishDashboard(const std::string&, const std::string&, const std::string&) {}
  virtual DashboardRequest readDashboardRequest() { return {}; }
  virtual uint32_t monotonicMs() const { return 0; }
  virtual SdSnapshot probeSd(const SdSpec&) { return {}; }
  virtual bool releaseSd() { return true; }
  virtual bool sdFilesAvailable() const { return false; }
  virtual bool sdFilesystemMounted() const { return false; }
  virtual SdSnapshot mountSd(const SdSpec&) { return {}; }
  virtual SdFileResult sdCreateDirectory(const std::string&) { return {}; }
  virtual SdFileResult sdUploadBegin(const std::string&, uint32_t, uint32_t) { return {}; }
  virtual SdFileResult sdUploadChunk(uint32_t, const std::string&) { return {}; }
  virtual SdFileResult sdUploadCommit() { return {}; }
  virtual SdFileResult sdUploadAbort() { return {}; }
  virtual SdFileResult sdReadFile(const std::string&, uint32_t, uint32_t) { return {}; }
  virtual SdFileResult sdListFiles(const std::string&, uint32_t, uint32_t) { return {}; }
  virtual bool wifiAvailable() const { return false; }
  virtual bool loadWifi(std::string&) { return false; }
  virtual bool saveWifi(const std::string&) { return false; }
  virtual bool stopWifi() { return false; }
  virtual bool startWifi(const std::string&, const std::string&) { return false; }
  virtual std::string wifiIp(const std::string&) { return ""; }
  virtual bool wirelessAvailable() const { return false; }
  virtual std::string wirelessStatus() const { return ""; }
  virtual std::string loadWirelessProfile() { return ""; }
  virtual bool saveWirelessProfile(const std::string&) { return false; }
  virtual bool applyWirelessProfile(const std::string&, std::string&) { return false; }
  virtual bool wirelessPublishEvent(const std::string&, const std::string&, uint32_t&, std::string&) { return false; }
  virtual std::string wirelessReadEvents(int) { return "{\"events\":[],\"dropped\":0,\"physical_verified\":false}"; }
  virtual std::string loadWirelessIndicator() { return ""; }
  virtual bool saveWirelessIndicator(const std::string&) { return false; }
  virtual bool wirelessExchange(const std::string&, std::string&, std::string&) { return false; }
  virtual bool clockAvailable() const { return false; }
  virtual bool loadClock(std::string&) { return false; }
  virtual bool saveClock(const std::string&) { return false; }
  virtual bool applyClock(const ClockSpec&) { return false; }
  virtual bool requestClockSync() { return false; }
  virtual void serviceClock(bool) {}
  virtual ClockSnapshot clockStatus() const { return {}; }
  virtual bool userDataResetAvailable() const { return false; }
  virtual bool recoveryBootAvailable() const { return false; }
  virtual bool validateOriginalFirmware() { return false; }
  virtual bool selectOriginalFirmware() { return false; }
  virtual bool resetUserData(bool) { return false; }
  virtual void scheduleRestart() {}
};

class DeviceCore {
 public:
  explicit DeviceCore(Hardware& hardware);
  void begin();
  std::string process(const std::string& line, uint32_t now_ms);
  void tick(uint32_t now_ms);
  // The ESP timer task also runs this while the main loop is in synchronous I/O.
  void checkMotionTimeouts(uint32_t now_ms, bool from_timer = false);
  // Called from the main-loop wireless service; never from a radio callback.
  void updateWirelessIndicator(bool connected, bool traffic, uint32_t now_ms);
  static bool validPin(int pin);
  static bool reservedPin(int pin);
  static bool adcPin(int pin);

 private:
  struct PageSettings {
    int slot = -1;
    std::string crc32;
    bool startup_enabled = false;
    std::string default_page;
  };
  Hardware& hardware_;
  std::array<PinMode, 49> modes_{};
  std::array<int, 49> values_{};
  struct PwmState {
    int requested_hz = 0;
    PwmTiming timing;
    double duty = 0;
  };
  std::array<PwmState, 49> pwm_{};
  struct MotorState {
    std::string name;
    int pwm_pin = -1, direction_pin = -1, other_direction_pin = -1, enable_pin = -1;
    int speed = 0, requested_speed = 0, last_direction = 0;
    uint32_t timeout_ms = 0, reversal_ms = 0, pwm_cycle_ms = 0;
    uint32_t deadline_ms = 0, stopped_ms = 0;
    bool enable_active_low = false, ready = false, timed_out = false, fault = false, signal_cut = false;
  };
  enum class EscPhase { Disarmed, Arming, Armed, TimedOut, Fault };
  struct EscState {
    int pin = -1, idle_us = 1000, max_us = 2000, throttle = 0;
    uint32_t arm_ms = 2000, timeout_ms = 500, deadline_ms = 0;
    bool ready = false, signal_cut = false;
    EscPhase phase = EscPhase::Disarmed;
  };
  struct StepperState {
    StepperSpec spec;
    bool ready = false, timed_out = false, fault = false;
  };
  // Configuration and pin ownership are changed only by the foreground.
  // Output state and access to drive pins are shared with the watchdog.
  std::mutex motion_mutex_;
  std::atomic<uint32_t> motion_session_deadline_ms_{0};
  std::array<MotorState, 2> motors_{};
  EscState esc_;
  StepperState stepper_;
  struct OutputGuard {
    uint32_t timeout_ms = 0;
    uint32_t updated_ms = 0;
    int safe_level = 0;
    bool tripped = false;
    bool fault = false;
  };
  std::array<OutputGuard, 49> output_guards_{};
  struct InputWatch {
    struct Edge {
      uint32_t time_ms = 0;
      int level = 0;
    };
    uint32_t changed_ms = 0;
    uint32_t dropped = 0;
    uint16_t debounce_ms = 0;
    uint8_t edge_mask = 0;
    uint8_t head = 0;
    uint8_t length = 0;
    int stable = 0;
    int pending = 0;
    std::array<Edge, kGpioEdgeCapacity> edges{};
    bool active() const { return debounce_ms != 0 || edge_mask != 0; }
  };
  std::array<InputWatch, 49> input_watches_{};
  struct PeripheralState {
    PeripheralSpec spec;
    bool claimed = false;
    bool ready = false;
  };
  std::array<PeripheralState, kPeripheralCount> peripherals_{};
  std::array<ServoSpec, kMaxServos> servos_{};
  size_t servo_count_ = 0;
  // Persistent definitions are separate from the devices claimed by this run.
  std::array<ServoSpec, kMaxServos> saved_servos_{};
  size_t saved_servo_count_ = 0;
  DisplaySpec saved_display_;
  uint32_t revision_ = 0;
  bool maintenance_ = false;
  bool storage_fault_ = false;
  std::string session_;
  uint32_t last_seen_ms_ = 0;
  std::array<int, 3> led_{};
  bool led_driver_ok_ = false;
  DisplaySpec display_;
  bool display_active_ = false;
  bool display_driver_ok_ = true;
  int display_brightness_ = 100;
  int display_rotation_override_ = -1;
  PageSettings page_settings_;
  PageProject page_project_;
  bool standalone_active_ = false;
  std::string shown_page_;
  std::map<std::string, std::string> page_text_overrides_;
  std::string page_error_;
  std::string upload_id_, upload_data_, aborted_upload_id_;
  size_t upload_expected_ = 0;
  uint32_t upload_crc_ = 0, upload_sequence_ = 0;
  AudioSpec audio_;
  bool audio_active_ = false, audio_driver_ok_ = true;
  bool audio_cleanup_fault_ = false;
  bool audio_recording_ = false, audio_playing_ = false;
  uint32_t audio_read_bytes_ = 0, audio_written_bytes_ = 0;
  SdSpec sd_spec_ = kOnboardCamera ? camSdSpec() : SdSpec{};
  SdSnapshot sd_report_;
  bool sd_claimed_ = false;
  ProgramModel program_;
  bool program_enabled_ = false, program_loop_ = false, program_running_ = false;
  bool program_boot_pending_ = false, program_waiting_ = false, program_context_active_ = false;
  bool internal_program_action_ = false;
  bool program_interactive_ = false;
  bool reset_pending_ = false;
  size_t program_pc_ = 0;
  uint32_t program_wait_since_ = 0, program_wait_ms_ = 0;
  std::string program_error_;
  struct ProgramTestResult {
    enum class State { Idle, Running, Passed, Failed };
    State state = State::Idle;
    std::string kind, detail;
    int64_t value = 0;
  } program_test_;
  struct ProgramAudioTest {
    enum class Phase { Capture, Tone, Replay };
    Phase phase = Phase::Capture;
    std::unique_ptr<uint8_t[]> recording;
    size_t samples = 0, position = 0;
    int frequency = 0, peak = 0, min_peak = 0;
  } program_audio_test_;
  struct ProgramNetworkTest {
    enum class Mode { Wifi, Web, Clock };
    Mode mode = Mode::Wifi;
    uint32_t started = 0, timeout = 0, sampled = 0;
  } program_network_test_;
  uint32_t program_sd_sequence_ = 0;
  std::array<ServoSpec, kMaxServos> program_previous_servos_{};
  size_t program_previous_servo_count_ = 0;
  DisplaySpec program_previous_display_;
  AudioSpec program_previous_audio_;
  struct ProgramCounter {
    bool active = false;
    std::string name;
    int64_t value = 0;
    uint32_t step = 1, interval_ms = 1000, last_ms = 0;
    int x = 0, y = 0, width = 0, height = 0;
    uint16_t color = 0xffff, background = 0;
  } program_counter_;
  struct ProgramVariable {
    std::string name;
    int64_t value = 0;
    int32_t step = 0;
    uint32_t interval_ms = 0, last_ms = 0;
  };
  std::vector<ProgramVariable> program_variables_;
  std::string program_page_;
  bool program_page_changed_ = false;
  std::map<std::string, int64_t> program_visible_values_;
  std::map<std::string, std::map<size_t, std::string>> program_page_text_overrides_;
  struct ProgramClockCache { std::string format, text; };
  std::map<size_t, ProgramClockCache> program_visible_clocks_;

  struct WifiProfile {
    std::string ssid, password;
  } wifi_saved_, wifi_candidate_;
  std::string wifi_ip_;
  const char* wifi_state_ = "unconfigured";
  const char* wifi_provisioning_ = "idle";
  const char* wifi_error_ = "";
  bool wifi_connecting_ = false, wifi_retry_ = false;
  uint32_t wifi_since_ = 0, wifi_last_sample_ = 0;

  void loadWifi();
  void tickWifi(uint32_t now_ms);
  void startWifi(const WifiProfile& profile, uint32_t now_ms);
  void failWifi(const char* error, uint32_t now_ms);
  void dispatchWifi(const std::string& op, JsonObjectConst args, JsonDocument& response, uint32_t now_ms);
  void dispatchWireless(const std::string& op, JsonObjectConst args, JsonDocument& response);
  struct WirelessIndicatorSpec {
    enum class Mode { Off, Rgb, Gpio };
    Mode mode = Mode::Off;
    int pin = -1, brightness = 8;
    std::array<int, 3> connected_color{{0, 8, 0}}, traffic_color{{0, 0, 8}};
  } wireless_indicator_;
  bool wireless_indicator_connected_ = false, wireless_indicator_traffic_ = false;
  bool wireless_indicator_pin_attached_ = false;
  int wireless_indicator_output_ = -1;
  std::string wireless_indicator_error_;
  void loadWirelessIndicator();
  bool parseWirelessIndicator(JsonObjectConst args, WirelessIndicatorSpec& spec) const;
  bool wirelessIndicatorPin(int pin) const;
  bool wirelessIndicatorConflict(const WirelessIndicatorSpec& spec) const;
  bool programIndicatorConflict(const ProgramModel& model) const;
  bool applyWirelessIndicator();
  bool releaseWirelessIndicator();
  void writeWirelessIndicatorInfo(JsonObject target) const;

  ClockSpec clock_spec_;
  bool clock_saved_ = false;
  std::string clock_record_, clock_error_;
  void loadClock();
  void tickClock(uint32_t now_ms);
  void writeClockInfo(JsonObject target) const;
  void dispatchClock(const std::string& op, JsonObjectConst args, JsonDocument& response);
  bool applyEffectiveClock(const ClockSpec& spec);

  void dispatch(JsonObjectConst request, JsonDocument& response, uint32_t now_ms);
  void dispatchUltrasonic(JsonObjectConst args, JsonDocument& response);
  void writePeripheralCapabilities(JsonObject target) const;
  const char* peripheralForPin(int pin) const;
  bool dispatchPeripheral(const std::string& op, JsonObjectConst args, JsonDocument& response);
  bool dispatchMotion(const std::string& op, JsonObjectConst args, JsonDocument& response, uint32_t now_ms);
  void configureMotor(JsonObjectConst args, JsonDocument& response, MotorState& motor);
  void configureEsc(JsonObjectConst args, JsonDocument& response);
  void configureStepper(JsonObjectConst args, JsonDocument& response);
  bool checkMotionPins(const std::array<int, 4>& pins, JsonDocument& response) const;
  bool releaseMotionPins(const std::array<int, 4>& pins);
  const char* motionForPin(int pin) const;
  bool motionPwmAvailable(int pin, int frequency_hz) const;
  bool stopMotionOutputs();
  bool driveMotor(MotorState& motor, int speed);
  bool motorWaiting(const MotorState& motor, uint32_t now_ms) const;
  bool idleMotor(MotorState& motor, uint32_t now_ms);
  bool releaseMotor(MotorState& motor, uint32_t now_ms);
  void reportMotor(JsonObject result, const MotorState& motor) const;
  bool setEscThrottle(int throttle);
  bool idleEsc(EscPhase phase);
  bool releaseEsc();
  void reportEsc(JsonObject result) const;
  bool releaseStepper();
  void reportStepper(JsonObject result);
  void serviceMotion(uint32_t now_ms);
  bool releasePeripheral(PeripheralKind kind);
  bool releasePeripherals();
  void writePwm(int pin, JsonObjectConst args, JsonDocument& response, uint32_t now_ms);
  void checkOutputGuards(uint32_t now_ms);
  bool tripOutputGuard(int pin);
  bool sampleGpioInput(int pin, uint32_t now_ms);
  void readGpioEdges(int pin, JsonObjectConst args, JsonDocument& response);
  void measureGpioPulse(int pin, JsonObjectConst args, JsonDocument& response);
  void readAdc(int pin, JsonObjectConst args, bool millivolts, JsonDocument& response);
  bool pwmFrequencyAvailable(int pin, int frequency_hz) const;
  void releaseGpio(int pin);
  void dispatchRestore(JsonObjectConst args, JsonDocument& response);
  bool stopOutputs(bool keep_safe_outputs = false);
  ServoSpec* findServo(const std::string& name);
  const ServoSpec* servoForPin(int pin) const;
  const ServoSpec* savedServo(const std::string& name) const;
  std::string pinOwner(int pin) const;
  void clearSessionConfiguration();
  bool displayConflict(const DisplaySpec& display, std::string& error) const;
  bool servoConflict(const ServoSpec& servo, std::string& error) const;
  bool claimSavedDisplay(std::string& error);
  void dispatchPeripheralConfigure(const std::string& op, JsonObjectConst args, JsonDocument& response);
  bool parseConfig(JsonObjectConst config, std::array<ServoSpec, kMaxServos>& out,
                   size_t& count, DisplaySpec& display, std::string& error,
                   bool ignore_audio = false, bool definitions_only = false) const;
  void writeConfig(JsonObject target) const;
  void writeSavedConfig(JsonObject target) const;
  std::string stateBlob(bool maintenance, uint32_t revision,
                        const std::array<ServoSpec, kMaxServos>& servos, size_t count,
                        const DisplaySpec& display, const PageSettings* pages = nullptr) const;
  void dispatchDisplay(const std::string& op, JsonObjectConst args, JsonDocument& response);
  DisplaySpec effectiveDisplaySpec() const;
  static void displaySize(const DisplaySpec&, int& width, int& height);
  void dispatchPages(const std::string& op, JsonObjectConst args, JsonDocument& response);
  void writePagesInfo(JsonObject target) const;
  bool loadPagesState(JsonObjectConst state, int version);
  bool pageFitsDisplay(const PageProject& project, const DisplaySpec& spec) const;
  bool showPage(const std::string& id, bool standalone);
  bool resumeDefaultPage();
  void clearPageUpload();
  void dispatchAudio(const std::string& op, JsonObjectConst args, JsonDocument& response);
  void writeAudioInfo(JsonObject target) const;
  bool audioPin(int pin) const;
  bool releaseAudioDevice(bool clear_config);
  void clearAudioSession();
  bool sdPin(int pin) const;
  bool releaseSdDevice();
  void writeSdInfo(JsonObject target) const;
  void dispatchSd(const std::string& op, JsonObjectConst args, JsonDocument& response);
  void dispatchSdFiles(const std::string& op, JsonObjectConst args, JsonDocument& response);
  void dispatchCamera(const std::string& op, JsonObjectConst args, JsonDocument& response);
  bool releaseCameraDevice();
  bool cameraEnabled() const { return camera_config_.profile != CameraProfile::None; }
  bool onboardCamera() const { return camera_config_.profile == CameraProfile::Onboard; }
  bool activeCameraPin(int pin) const;
  bool activeOnboardSdPin(int pin) const { return onboardCamera() && pin >= 38 && pin <= 40; }
  bool pinReserved(int pin) const;
  bool cameraConfigCompatible(const CameraConfig&, std::string&);
  void loadCameraConfig();
  void dispatchCameraConfig(const std::string&, JsonObjectConst, JsonDocument&);
  void dispatchCameraSensor(const std::string&, JsonObjectConst, JsonDocument&);
  CameraConfig camera_config_;
  std::string camera_config_error_;
  CameraFrame camera_frame_;
  uint32_t camera_frame_id_ = 0;
  bool camera_wifi_active_ = false;
  bool camera_web_active_ = false;
  bool camera_web_green_ = false;
  bool camera_web_enabled_ = true;
  std::string camera_web_ip_;
  const char* camera_web_error_ = "";
  uint32_t camera_web_attempt_ms_ = 0;
  void tickCameraWeb(uint32_t now_ms);
  void updateCameraWebLed(bool active, uint32_t now_ms);
  enum class VoicePhase { Ready, WaitingWifi, WaitingClock, Recording, WaitingReply, Playing, Error };
  StandaloneVoiceConfig voice_config_;
  VoicePhase voice_phase_ = VoicePhase::Ready;
  bool voice_active_ = false, voice_button_armed_ = false;
  int voice_button_raw_ = -1, voice_button_stable_ = -1;
  uint32_t voice_button_since_ = 0, voice_retry_ms_ = 0;
  const char* voice_error_ = "";
  VoicePcm voice_pcm_;
  size_t voice_offset_ = 0;
  void loadVoiceAssistant();
  void dispatchVoiceAssistant(const std::string& op, JsonObjectConst args, JsonDocument& response);
  bool voicePaused() const;
  bool voicePinsAvailable(const StandaloneVoiceConfig& spec) const;
  void tickVoiceAssistant(uint32_t now_ms);
  bool startVoiceAssistant(uint32_t now_ms);
  bool voiceButtonPressed(uint32_t now_ms);
  void stopVoiceAssistant();
  void finishVoiceRound(const char* error = "", const VoiceGatewayResult* reply = nullptr);
  void drawVoiceReply(const VoiceGatewayResult& reply, const std::string& title);
  void drawVoiceText(const std::string& title, const std::string& body = {});

  std::string camera_display_host_;
  std::string live_display_host_;
  std::array<std::string, 2> live_display_lines_;
  uint32_t live_display_overlay_at_ = 0, live_display_frame_at_ = 0;
  uint32_t live_display_overlay_drawn_ = 0;
  bool live_display_overlay_valid_ = false, live_display_overlay_dirty_ = false;
  CameraFormat camera_display_format_ = CameraFormat::Jpeg;
  const char* camera_display_error_ = "";
  bool camera_display_active_ = false, camera_display_mirror_x_ = false;
  uint32_t camera_display_attempt_ms_ = 0, camera_display_drawn_ = 0;
  uint32_t camera_display_spi_hz_ = kTftSpiHz;
  uint64_t camera_display_draw_total_ms_ = 0;
  CameraDisplayFrame camera_display_last_;
  uint32_t effectiveCameraDisplaySpiHz() const;
  void loadCameraDisplay();
  void tickCameraDisplay(uint32_t now_ms);
  void writeCameraDisplay(JsonObject) const;
  void dispatchCameraDisplay(const std::string&, JsonObjectConst, JsonDocument&);
  void dispatchLiveDisplay(const std::string&, JsonObjectConst, JsonDocument&, uint32_t now_ms);
  bool drawLiveDisplayOverlay(int width, int top, uint32_t now_ms);
  void loadDashboard();
  void tickDashboard(uint32_t);
  void dispatchDashboard(const std::string&, JsonObjectConst, JsonDocument&);
  bool saveDashboard(JsonObjectConst);
  bool dashboard_enabled_ = true, dashboard_active_ = false;
  uint32_t dashboard_attempt_ms_ = 0;
  uint32_t dashboard_publish_ms_ = 0;
  std::string dashboard_ip_, dashboard_error_, dashboard_token_, dashboard_layout_, dashboard_result_;
  std::string dashboard_published_;
  void loadProgram();
  void writeProgramInfo(JsonObject target) const;
  void dispatchProgram(const std::string& op, JsonObjectConst args, JsonDocument& response, uint32_t now_ms);
  bool validateProgram(const std::string& source, ProgramModel& model, std::string& error) const;
  std::string programState(const ProgramModel& model, bool enabled, bool loop) const;
  bool startProgram(uint32_t now_ms, bool interactive = false);
  void tickProgram(uint32_t now_ms);
  void failProgram(const std::string& error);
  void writeProgramTestInfo(JsonObject target) const;
  void startProgramTest(const std::string& op, JsonObjectConst args, uint32_t now_ms);
  void tickProgramTest(uint32_t now_ms);
  void cancelProgramTest();
  void finishProgramTest(bool passed, std::string detail, int64_t value = 0);
  std::string programAudioCommand(const char* op, JsonObjectConst args);
  void startProgramAudioTest(JsonObjectConst args);
  void tickProgramAudioTest();
  void finishProgramAudioTest(bool passed, std::string detail, int64_t value = 0);
  void runProgramSdTest(JsonObjectConst args, uint32_t now_ms);
  void runProgramCameraTest(JsonObjectConst args);
  bool showProgramCameraFrame(const CameraFrame& frame);
  bool programCameraTestPending() const;
  void startProgramNetworkTest(JsonObjectConst args, uint32_t now_ms);
  void tickProgramNetworkTest(uint32_t now_ms);
  void restoreProgramConfiguration();
  bool renderProgramCounter();
  void tickProgramCounter(uint32_t now_ms);
  ProgramVariable* findProgramVariable(const std::string& name);
  bool tickProgramVariables(uint32_t now_ms);
  bool renderProgramPage();
  void clearProgramPage(bool clear_text_overrides = true);
};

}  // namespace ai_maker
