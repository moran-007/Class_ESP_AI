#pragma once
#include "device_core.h"
#include "board_rgb.h"
#include "board_display.h"
#include "board_audio.h"
#include "board_clock.h"
#include "board_sd.h"
#include "board_wireless.h"
#include <Arduino.h>
#include <Preferences.h>

namespace ai_maker {

class EspHardware final : public Hardware {
 public:
  void begin();
  std::string bootId() const override { return boot_id_; }
  std::string loadState() override;
  bool saveState(const std::string& state) override;
  std::string loadProgramState() override;
  bool saveProgramState(const std::string& state) override;
  std::string loadPageSlot(int slot) override;
  bool savePageSlot(int slot, const std::string& data) override;
  bool erasePageSlot(int slot) override;
  bool configurePin(int pin, PinMode mode) override;
  void releasePin(int pin) override;
  bool writeDigital(int pin, int value) override;
  int readDigital(int pin) override;
  int readAdc(int pin) override;
  bool writePwm(int pin, int duty) override;
  bool writeServo(int pin, int pulse_us) override;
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
  uint32_t monotonicMs() const override { return millis(); }
  SdSnapshot probeSd(const SdSpec& spec) override { return sd_.probe(spec); }
  bool releaseSd() override { return sd_.release(); }
  bool sdFilesAvailable() const override { return true; }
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
  BoardSd sd_;
  BoardWireless wireless_;
  std::array<int, 8> channels_{{-1, -1, -1, -1, -1, -1, -1, -1}};
  bool attach(int pin, bool servo);
};
}  // namespace ai_maker
