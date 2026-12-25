#pragma once
#include "device_core.h"
#include "board_rgb.h"
#include "board_display.h"
#include "board_audio.h"
#include "board_clock.h"
#include "board_sd.h"
#include "board_wireless.h"
#include "board_encoder.h"
#include "board_ir_receiver.h"
#include "board_ws2812.h"
#include "board_stepper.h"
#include <Arduino.h>
#include <Preferences.h>
#if defined(AI_MAKER_CAM_BOARD) || defined(AI_MAKER_UNIFIED_BOARD)
#include <esp_camera.h>
#include <esp_http_server.h>
#include <atomic>
#endif
#ifdef AI_MAKER_UNIFIED_BOARD
#include "board_voice_gateway.h"
#include <esp_wifi_types.h>
#include <mutex>
#endif

namespace ai_maker {

class EspHardware final : public Hardware {
 public:
  void begin();
  void beginMotionWatchdog(DeviceCore& core);
  std::string bootId() const override { return boot_id_; }
  std::string loadState() override;
  bool saveState(const std::string& state) override;
  std::string loadProgramState() override;
  bool saveProgramState(const std::string& state) override;
  std::string loadPageSlot(int slot) override;
  bool savePageSlot(int slot, const std::string& data) override;
  bool erasePageSlot(int slot) override;
  bool configurePin(int pin, PinMode mode, int initial) override;
  void releasePin(int pin) override;
  bool writeDigital(int pin, int value) override;
  int readDigital(int pin) override;
  int measureEcho(int trigger_pin, int echo_pin, int timeout_us) override;
  int measurePulse(int pin, int level, int timeout_us) override;
  int readAdc(int pin) override;
  AdcResult readAdcSamples(int pin, AdcAttenuation attenuation, bool millivolts, int* readings, size_t count) override;
  bool configurePwm(int pin, int frequency_hz, PwmTiming& timing) override;
  bool writePwm(int pin, double duty, int resolution_bits) override;
  int backlightChannelPwmPin() const override { return channels_[kBacklightPwmChannel]; }
  bool writeServo(int pin, int pulse_us) override;
  bool motionAvailable() const override { return motion_watchdog_ != nullptr; }
  bool configureMotionPwm(int pin, int frequency_hz, PwmTiming& timing) override;
  bool releaseMotionPin(int pin) override;
  bool cutMotionPwm(int pin) override;
  bool startStepper(const StepperSpec& spec) override;
  bool moveStepper(int steps) override { return stepper_.move(steps); }
  bool stopStepper() override { return stepper_.stop(); }
  bool releaseStepper() override { return stepper_.end(); }
  StepperStatus stepperStatus() override { return stepper_.status(); }
  void waitEscIdleFrames() override { delay(45); }
  bool peripheralsAvailable() const override { return true; }
  bool startPeripheral(PeripheralKind kind, const PeripheralSpec& spec) override;
  bool stopPeripheral(PeripheralKind kind, const PeripheralSpec& spec) override;
  TransferResult transferPeripheral(PeripheralKind kind, const PeripheralSpec& spec,
                                    const PeripheralTransfer& transfer, std::string& received) override;
  bool readEncoder(int& count) override { return encoder_.read(count); }
  bool clearEncoder() override { return encoder_.clear(); }
  void pollIrReceiver() override { ir_receiver_.tick(); }
  bool readIrFrame(IrFrame& frame) override { return ir_receiver_.read(frame); }
  bool writeLed(int red, int green, int blue) override;
  bool beginDisplay(const DisplaySpec& spec) override { return display_.begin(spec); }
  bool rotationDisplay(int value) override { return display_.rotation(value); }
  bool fillDisplay(uint16_t color) override { return display_.fill(color); }
  bool textDisplay(int x, int y, const std::string& value, uint16_t color) override { return display_.text(x, y, value, color); }
  bool rectDisplay(int x, int y, int w, int h, uint16_t color, bool filled) override { return display_.rect(x, y, w, h, color, filled); }
  bool lineDisplay(int x0, int y0, int x1, int y1, uint16_t color) override { return display_.line(x0, y0, x1, y1, color); }
  bool bitmapDisplay(int x, int y, int width, int height, const uint16_t* pixels) override { return display_.image(x, y, width, height, pixels); }
  bool brightnessDisplay(int percent) override { return display_.brightness(percent); }
  bool releaseDisplay() override { return display_.release(); }
  bool beginAudio(const AudioSpec& spec) override { return audio_.begin(spec); }
  bool startAudioCapture() override { return audio_.startCapture(); }
  size_t readAudio(uint8_t* data, size_t bytes) override { return audio_.read(data, bytes); }
  bool startAudioPlayback() override { return audio_.startPlayback(); }
  size_t writeAudio(const uint8_t* data, size_t bytes) override { return audio_.write(data, bytes); }
  bool finishAudioPlayback() override { return audio_.finishPlayback(); }
  bool stopAudioIO() override { return audio_.stopIO(); }
  bool releaseAudio() override { return audio_.release(); }
  bool sdAvailable() const override { return true; }
#if defined(AI_MAKER_CAM_BOARD) || defined(AI_MAKER_UNIFIED_BOARD)
  const char* captureCamera(CameraFormat format, CameraFrame& result) override;
  bool releaseCamera() override;
  const char* startCameraWifi(CameraFormat format, std::string& token, uint16_t& port) override;
  bool stopCameraWifi() override;
  bool loadCameraWebEnabled() override;
  bool saveCameraWebEnabled(bool enabled) override;
  const char* startCameraWeb(const std::string& local) override;
  bool cameraWebReceiving(uint32_t now_ms) const override;
#endif
#ifdef AI_MAKER_UNIFIED_BOARD
  std::string loadCameraConfig() override;
  bool saveCameraConfig(const std::string&) override;
  uint16_t loadCameraSensorPid() override;
  bool saveCameraSensorPid(uint16_t) override;
  void applyCameraConfig(const CameraConfig& config) override { camera_config_ = config; }
  std::string loadDashboard() override;
  bool saveDashboard(const std::string&) override;
  std::string loadDashboardAccess() override;
  bool saveDashboardAccess(const std::string&) override;
  std::string loadCameraDisplay() override;
  bool saveCameraDisplay(const std::string&) override;
  bool startCameraDisplay(const std::string&, CameraFormat, int, int, bool) override;
  void stopCameraDisplay() override;
  CameraDisplayFrame takeCameraDisplayFrame() override;
  void returnCameraDisplayFrame() override;
  CameraDisplayFeed cameraDisplayFeed() const override;
  bool loadVoiceAssistant(std::string& settings) override;
  bool saveVoiceAssistant(const std::string& settings) override;
  VoicePcm allocateVoicePcm(size_t size) override { return BoardVoiceGateway::allocate(size); }
  bool startVoiceDialogue(const StandaloneVoiceConfig& config, VoicePcm pcm) override {
    return voice_gateway_.start(config, std::move(pcm));
  }
  VoiceGatewayResult takeVoiceDialogue() override { return voice_gateway_.takeResult(); }
  void cancelVoiceDialogue() override { voice_gateway_.cancel(); }
  bool videoDisplay(int x, int y, int width, int height, uint16_t* pixels, uint32_t spi_hz) override {
    return display_.video(x, y, width, height, pixels, spi_hz);
  }
  bool benchmarkDisplaySpi(uint32_t spi_hz, DisplaySpiBenchmark& result) override {
    return display_.benchmarkSpi(spi_hz, result);
  }
  const char* startDashboard(const std::string&) override;
  bool stopDashboard() override;
  void enableDashboardCamera(bool enabled) override;
  void publishDashboard(const std::string&, const std::string&, const std::string&) override;
  DashboardRequest readDashboardRequest() override;
#endif
  uint32_t monotonicMs() const override { return millis(); }
  SdSnapshot probeSd(const SdSpec& spec) override { return sd_.probe(spec); }
  bool releaseSd() override { return sd_.release(); }
  bool sdFilesAvailable() const override {
#ifdef AI_MAKER_UNIFIED_BOARD
    return camera_config_.profile != CameraProfile::Onboard;
#else
    return !kOnboardCamera;
#endif
  }
  bool sdFilesystemMounted() const override { return sd_.filesystemMounted(); }
  SdSnapshot mountSd(const SdSpec& spec) override { return sd_.mount(spec); }
  SdFileResult sdCreateDirectory(const std::string& name) override { return sd_.createDirectory(name); }
  SdFileResult sdUploadBegin(const std::string& path, uint32_t size, uint32_t crc) override { return sd_.uploadBegin(path, size, crc); }
  SdFileResult sdUploadChunk(uint32_t offset, const std::string& data) override { return sd_.uploadChunk(offset, data); }
  SdFileResult sdUploadCommit() override { return sd_.uploadCommit(); }
  SdFileResult sdUploadAbort() override { return sd_.uploadAbort(); }
  SdFileResult sdReadFile(const std::string& path, uint32_t offset, uint32_t bytes) override { return sd_.readFile(path, offset, bytes); }
  SdFileResult sdListFiles(const std::string& path, uint32_t offset, uint32_t limit) override { return sd_.listFiles(path, offset, limit); }
  bool wifiAvailable() const override { return !wireless_.usesEspNow(); }
  bool loadWifi(std::string& profile) override;
  bool saveWifi(const std::string& profile) override;
  bool stopWifi() override;
  bool startWifi(const std::string& ssid, const std::string& password) override;
  std::string wifiIp(const std::string& ssid) override;
  bool wirelessAvailable() const override;
  std::string wirelessStatus() const override { return wireless_.status(); }
  std::string loadWirelessProfile() override;
  bool saveWirelessProfile(const std::string& profile) override;
  bool applyWirelessProfile(const std::string& stored, std::string& error) override { return wireless_.apply(stored, error); }
  bool wirelessPublishEvent(const std::string& name, const std::string& data, uint32_t& sequence, std::string& error) override {
    return wireless_.publishEvent(name, data, sequence, error);
  }
  std::string wirelessReadEvents(int limit) override { return wireless_.readEvents(limit); }
  std::string loadWirelessIndicator() override;
  bool saveWirelessIndicator(const std::string& settings) override;
  bool wirelessExchange(const std::string& request, std::string& response, std::string& error) override {
    return wireless_.exchange(request, response, error);
  }
  void serviceWireless(DeviceCore& device) { wireless_.service(device); }
  bool clockAvailable() const override { return wifiAvailable(); }
  bool loadClock(std::string& settings) override;
  bool saveClock(const std::string& settings) override;
  bool applyClock(const ClockSpec& spec) override { return clock_.configure(spec); }
  bool requestClockSync() override { return clock_.requestSync(); }
  void serviceClock(bool connected) override { clock_.service(connected); }
  ClockSnapshot clockStatus() const override { return clock_.snapshot(); }
  bool userDataResetAvailable() const override { return true; }
  bool recoveryBootAvailable() const override { return true; }
  bool validateOriginalFirmware() override;
  bool selectOriginalFirmware() override;
  bool resetUserData(bool keep_wifi) override;
  void scheduleRestart() override { restart_requested_ = true; }
  void serviceRestart();

 private:
  Preferences preferences_;
  bool storage_ready_ = false;
  bool preferences_open_ = false;
  bool restart_requested_ = false;
  std::string boot_id_;
  BoardRgb rgb_{kBuiltinRgbPin};
  BoardDisplay display_;
  BoardAudio audio_;
  BoardClock clock_;
#ifdef AI_MAKER_UNIFIED_BOARD
  BoardVoiceGateway voice_gateway_;
#endif
  BoardSd sd_;
#if defined(AI_MAKER_CAM_BOARD) || defined(AI_MAKER_UNIFIED_BOARD)
  CameraConfig camera_config_;
  camera_fb_t* camera_buffer_ = nullptr;
  bool camera_initialized_ = false;
  bool camera_clock_routed_ = false;
  CameraFormat camera_format_ = CameraFormat::Auto;
  framesize_t camera_size_ = FRAMESIZE_INVALID;
  httpd_handle_t camera_http_ = nullptr;
  std::array<char, 33> camera_token_{};
  std::string camera_web_host_;
  uint32_t camera_web_network_ = 0;
  uint32_t camera_web_mask_ = 0;
  std::atomic<uint32_t> camera_web_frame_ms_{0};
  uint32_t camera_wifi_frame_id_ = 0;
  const char* initializeCamera(CameraFormat format, int& driver_error,
                               framesize_t size = FRAMESIZE_QQVGA, bool wide = false,
                               int xclk_hz = kCameraClockHz, bool continuous_jpeg = false);
  const char* takeCameraFrame(CameraFrame& frame);
  const char* takeFreshCameraFrame(CameraFrame& frame, int64_t requested_us, unsigned attempts = 2);
  int64_t cameraFrameTimeUs() const;
  void returnCameraFrame();
  bool releaseCameraInternal();
  esp_err_t sendCameraHttpFrame(httpd_req_t*, uint32_t& sequence, bool track,
                               bool require_qvga = false, bool reduce = false, bool fresh = false);
  esp_err_t sendCameraHttpBody(httpd_req_t*, const CameraFrame&, uint32_t& sequence, bool track,
                               bool photo = false);
  static esp_err_t cameraHttpFrame(httpd_req_t* request);
  static esp_err_t cameraHttpPage(httpd_req_t* request);
  bool cameraRequestAllowed(httpd_req_t* request, bool frame) const;
  const char* openCameraHttp(uint16_t port, bool web);
#endif
#ifdef AI_MAKER_UNIFIED_BOARD
  struct CameraDisplayRequest {
    std::string host;
    CameraFormat format = CameraFormat::Jpeg;
    int width = 0, height = 0;
    bool mirror_x = false;
    uint32_t generation = 0;
  };
  mutable std::mutex camera_display_mutex_;
  wifi_ps_type_t camera_display_previous_ps_ = WIFI_PS_NONE;
  CameraDisplayRequest camera_display_request_;
  CameraDisplayFeed camera_display_feed_;
  std::atomic<uint32_t> camera_display_generation_{0};
  struct CameraDisplayPacket {
    int slot = -1;
    size_t bytes = 0;
    uint32_t crc = 0;
  };
  TaskHandle_t camera_display_task_ = nullptr, camera_display_decode_task_ = nullptr;
  std::array<uint8_t*, 3> camera_display_payloads_{};
  std::array<uint16_t*, 3> camera_display_pixels_{};
  CameraDisplayPacket camera_display_packet_;
  CameraDisplayFrame camera_display_pending_;
  int camera_display_decoding_slot_ = -1;
  int camera_display_ready_slot_ = -1, camera_display_drawing_slot_ = -1;
  static void cameraDisplayTask(void*);
  static void cameraDisplayDecodeTask(void*);
  void cameraDisplayLoop();
  void cameraDisplayDecodeLoop();
  int cameraDisplayReceiveSlot();
  const char* receiveCameraDisplay(const CameraDisplayRequest&, bool live, int& http_status);
  const char* queueCameraDisplay(const CameraDisplayRequest&, int slot, size_t bytes, uint32_t crc);
  std::mutex camera_mutex_, dashboard_mutex_;
  std::atomic<bool> dashboard_camera_{false};
  std::atomic<uint32_t> dashboard_jpeg_used_ms_{0};
  httpd_handle_t dashboard_http_ = nullptr;
  std::string dashboard_host_, dashboard_status_, dashboard_layout_, dashboard_token_;
  DashboardRequest dashboard_request_;
  uint32_t dashboard_mask_ = 0, dashboard_network_ = 0;
  uint32_t dashboard_frame_id_ = 0, dashboard_camera_retry_ms_ = 0;
  bool dashboard_camera_retry_ = false;
  bool dashboard_camera_qvga_ = false;
  bool dashboard_camera_wide_ = false;
  const char* ensureDashboardCamera();
  const char* ensureDashboardJpegCamera();
  struct DashboardViewer {
    EspHardware* board = nullptr;
    TaskHandle_t task = nullptr;
    httpd_req_t* request = nullptr;
    int fd = -1;
    uint32_t epoch = 0;
    bool live = false, closing = false;
  };
  std::mutex dashboard_stream_mutex_;
  std::array<DashboardViewer, 2> dashboard_viewers_{};
  TaskHandle_t dashboard_capture_task_ = nullptr;
  std::atomic<bool> dashboard_capture_requested_{false};
  std::atomic<bool> dashboard_direct_capture_{false};
  std::atomic<uint32_t> dashboard_rgb_until_ms_{0};
  CameraStreamMode dashboard_stream_mode_;
  uint8_t* dashboard_latest_frame_ = nullptr;
  size_t dashboard_latest_size_ = 0;
  uint32_t dashboard_stream_epoch_ = 0;
  uint32_t dashboard_latest_seq_ = 0, dashboard_latest_crc_ = 0;
  int64_t dashboard_latest_us_ = 0;
  const char* dashboard_stream_error_ = nullptr;
  static void dashboardCaptureTask(void*);
  static void dashboardViewerTask(void*);
  bool startDashboardCapture();
  bool startDashboardCaptureLocked(CameraStreamMode);
  void resetDashboardStreamLocked();
  void cancelDashboardCapture();
  bool drainDashboardViewers();
  void dashboardCaptureLoop();
  esp_err_t openDashboardViewer(httpd_req_t*, bool live, CameraStreamMode);
  esp_err_t sendDashboardViewer(httpd_req_t*, uint32_t epoch, bool live, CameraStreamMode);
  esp_err_t dashboardPhoto(httpd_req_t*, const CameraPhotoSize&, CameraFormat);
  bool dashboardAllowed(httpd_req_t*, bool write) const;
  static esp_err_t dashboardGet(httpd_req_t*);
  static esp_err_t dashboardPost(httpd_req_t*);
#endif
  BoardWireless wireless_;
  BoardEncoder encoder_;
  BoardIrReceiver ir_receiver_;
  BoardWs2812 ws2812_;
  BoardStepper stepper_;
  esp_timer_handle_t motion_watchdog_ = nullptr;
  std::array<bool, 49> motion_pin_held_{};
  SPIClass peripheral_spi_{HSPI};
  std::array<int, 8> channels_{{-1, -1, -1, -1, -1, -1, -1, -1}};
  bool attach(int pin, bool servo, int frequency_hz, int resolution_bits);
};
}  // namespace ai_maker
