#pragma once
#include "device_core.h"
#include "audio_types.h"
#include <array>
#include <string>
#include <utility>
#include <vector>

class FakeHardware : public ai_maker::Hardware {
 public:
  std::string state;
  std::string program_state;
  bool program_save_ok = true;
  size_t program_saves = 0;
  std::string loadProgramState() override { return program_state; }
  bool saveProgramState(const std::string& value) override {
    ++program_saves;
    if (!program_save_ok) return false;
    program_state = value; return true;
  }
  std::array<std::string, 2> page_slots;
  bool page_save_ok = true, page_erase_ok = true;
  bool save_ok = true;
  bool output_ok = true;
  size_t saves = 0;
  size_t releases = 0;
  size_t servo_writes = 0;
  size_t digital_writes = 0;
  size_t led_writes = 0;
  int adc_value = 1234;
  ai_maker::AdcResult adc_status = ai_maker::AdcResult::Ok;
  ai_maker::AdcAttenuation adc_attenuation = ai_maker::AdcAttenuation::Db12;
  std::vector<int> adc_samples;
  std::vector<int> adc_mv_samples;
  int pulse_width_us = 580;
  int measured_pulse_level = -1;
  int echo_us = 5800;
  int encoder_count = 0;
  bool peripheral_start_ok = true, peripheral_stop_ok = true;
  std::string uart_buffer;
  std::string strip_rgb;
  ai_maker::IrFrame ir_frame;
  uint32_t clock_ms = 0;
  uint32_t ir_poll_duration_ms = 0;
  size_t echo_measurements = 0;
  std::array<int, 3> led{};
  std::array<int, 49> digital{};
  std::array<double, 49> pwm{};
  std::array<int, 4> pwm_pins{{-1, -1, -1, -1}};
  bool trace_motion = false;
  std::vector<std::pair<int, double>> motion_writes;
  int fail_pwm_pin = -1;
  uint32_t pwm_write_delay_ms = 0;
  size_t esc_idle_waits = 0;
  ai_maker::StepperSpec stepper_spec;
  ai_maker::StepperStatus stepper_status;
  std::array<int, 49> pulse{};
  std::array<ai_maker::PinMode, 49> modes{};
  bool display_active = false;
  ai_maker::DisplaySpec display;
  int display_brightness = 100;
  size_t display_writes = 0;
  size_t display_rotations = 0;
  bool audio_begin_ok = true, audio_capture_ok = true, audio_play_ok = true;
  bool audio_read_ok = true, audio_write_ok = true, audio_finish_ok = true;
  bool audio_stop_ok = true, audio_release_ok = true;
  bool audio_read_partial = false, audio_write_partial = false;
  bool audio_active = false, audio_capturing = false, audio_playing = false;
  size_t audio_begins = 0, audio_capture_starts = 0, audio_play_starts = 0;
  size_t audio_reads = 0, audio_writes = 0, audio_finishes = 0;
  size_t audio_stops = 0, audio_releases = 0, audio_sample_index = 0;
  ai_maker::AudioSpec audio_spec;
  std::vector<uint8_t> audio_written;
  std::string bootId() const override { return "native-test-boot"; }
  std::string loadState() override { return state; }
  bool saveState(const std::string& value) override {
    ++saves;
    if (!save_ok) return false;
    state = value;
    return true;
  }
  std::string loadPageSlot(int slot) override { return page_slots.at(slot); }
  bool savePageSlot(int slot, const std::string& value) override {
    if (!page_save_ok) return false;
    page_slots.at(slot) = value; return true;
  }
  bool erasePageSlot(int slot) override {
    if (!page_erase_ok) return false;
    page_slots.at(slot).clear(); return true;
  }
  bool configurePin(int pin, ai_maker::PinMode mode, int initial) override {
    if (!output_ok) return false;
    modes[pin] = mode;
    if (mode == ai_maker::PinMode::Output || mode == ai_maker::PinMode::OutputOpenDrain) digital[pin] = initial;
    return true;
  }
  void releasePin(int pin) override {
    ++releases;
    modes[pin] = ai_maker::PinMode::Unset;
    for (int& assigned : pwm_pins) if (assigned == pin) assigned = -1;
    digital[pin] = pulse[pin] = 0;
    pwm[pin] = 0;
  }
  bool writeDigital(int pin, int value) override {
    ++digital_writes;
    if (!output_ok) return false;
    digital[pin] = value;
    if (trace_motion) motion_writes.emplace_back(pin, value);
    return true;
  }
  int readDigital(int pin) override { return digital[pin]; }
  int measureEcho(int trigger_pin, int echo_pin, int timeout_us) override {
    ++echo_measurements;
    if (modes[trigger_pin] != ai_maker::PinMode::Output || digital[trigger_pin] != 0 ||
        modes[echo_pin] != ai_maker::PinMode::InputPulldown) return -1;
    return echo_us <= timeout_us ? echo_us : 0;
  }
  int readAdc(int) override { return adc_value; }
  ai_maker::AdcResult readAdcSamples(int pin, ai_maker::AdcAttenuation attenuation, bool millivolts,
                                    int* result, size_t count) override {
    adc_attenuation = attenuation;
    if (adc_status != ai_maker::AdcResult::Ok) return adc_status;
    const auto& source = millivolts ? adc_mv_samples : adc_samples;
    for (size_t i = 0; i < count; ++i) result[i] = i < source.size() ? source[i] : (millivolts ? 900 : readAdc(pin));
    return ai_maker::AdcResult::Ok;
  }
  int measurePulse(int, int level, int timeout_us) override {
    measured_pulse_level = level;
    return pulse_width_us <= timeout_us ? pulse_width_us : 0;
  }
  bool configurePwm(int pin, int frequency_hz, ai_maker::PwmTiming& timing) override {
    if (!output_ok) return false;
    for (int& assigned : pwm_pins) {
      if (assigned >= 0) continue;
      assigned = pin;
      modes[pin] = ai_maker::PinMode::Pwm;
      int bits = ai_maker::kLegacyPwmResolution;
      while (frequency_hz * (1 << bits) > 40000000) --bits;
      timing = {frequency_hz, bits};
      return true;
    }
    return false;
  }
  int backlightChannelPwmPin() const override { return pwm_pins[ai_maker::kBacklightPwmChannel]; }
  bool writePwm(int pin, double duty, int) override {
    if (!output_ok || pin == fail_pwm_pin) return false;
    pwm[pin] = duty;
    clock_ms += pwm_write_delay_ms;
    if (trace_motion) motion_writes.emplace_back(pin, duty);
    return true;
  }
  bool writeServo(int pin, int pulse_us) override {
    ++servo_writes;
    if (!output_ok) return false;
    pulse[pin] = pulse_us;
    return true;
  }
  bool motionAvailable() const override { return true; }
  bool cutMotionPwm(int pin) override {
    pwm[pin] = 0;
    return true;
  }
  bool startStepper(const ai_maker::StepperSpec& spec) override {
    stepper_spec = spec;
    stepper_status = {};
    return configurePin(spec.enable_pin, ai_maker::PinMode::Output, spec.enable_active_low) &&
           configurePin(spec.step_pin, ai_maker::PinMode::Output, 0) &&
           configurePin(spec.dir_pin, ai_maker::PinMode::Output, 0);
  }
  bool moveStepper(int steps) override {
    const bool enabled = writeDigital(stepper_spec.enable_pin, !stepper_spec.enable_active_low);
    if (enabled) stepper_status = {ai_maker::StepperPhase::Moving, steps, 0};
    return enabled;
  }
  bool stopStepper() override {
    if (stepper_spec.enable_pin < 0) return true;
    if (!writeDigital(stepper_spec.enable_pin, stepper_spec.enable_active_low)) return false;
    if (stepper_status.phase == ai_maker::StepperPhase::Moving) stepper_status.phase = ai_maker::StepperPhase::Stopped;
    return true;
  }
  bool releaseStepper() override {
    if (!stopStepper()) return false;
    stepper_spec = {};
    return true;
  }
  ai_maker::StepperStatus stepperStatus() override { return stepper_status; }
  void waitEscIdleFrames() override { ++esc_idle_waits; }
  bool peripheralsAvailable() const override { return true; }
  bool startPeripheral(ai_maker::PeripheralKind, const ai_maker::PeripheralSpec&) override { return peripheral_start_ok; }
  bool stopPeripheral(ai_maker::PeripheralKind kind, const ai_maker::PeripheralSpec&) override {
    if (!peripheral_stop_ok) return false;
    if (kind == ai_maker::PeripheralKind::Uart) uart_buffer.clear();
    if (kind == ai_maker::PeripheralKind::Ir) ir_frame = {};
    if (kind == ai_maker::PeripheralKind::Ws2812) strip_rgb.clear();
    if (kind == ai_maker::PeripheralKind::Encoder) encoder_count = 0;
    return true;
  }
  ai_maker::TransferResult transferPeripheral(ai_maker::PeripheralKind kind, const ai_maker::PeripheralSpec&,
      const ai_maker::PeripheralTransfer& transfer, std::string& received) override {
    if (kind == ai_maker::PeripheralKind::I2c) received.assign(transfer.receive, static_cast<char>(transfer.address));
    if (kind == ai_maker::PeripheralKind::Spi) received = transfer.transmit;
    if (kind == ai_maker::PeripheralKind::Ws2812) strip_rgb = transfer.transmit;
    if (kind == ai_maker::PeripheralKind::Uart) {
      uart_buffer += transfer.transmit;
      received = uart_buffer.substr(0, transfer.receive);
      uart_buffer.erase(0, received.size());
    }
    return ai_maker::TransferResult::Ok;
  }
  bool readIrFrame(ai_maker::IrFrame& frame) override {
    if (!ir_frame.protocol) return false;
    frame = ir_frame;
    ir_frame = {};
    return true;
  }
  void pollIrReceiver() override { clock_ms += ir_poll_duration_ms; }
  uint32_t monotonicMs() const override { return clock_ms; }
  bool readEncoder(int& count) override { count = encoder_count; return true; }
  bool clearEncoder() override { encoder_count = 0; return true; }
  bool writeLed(int red, int green, int blue) override {
    ++led_writes;
    if (!output_ok) return false;
    led = {red, green, blue};
    return true;
  }
  bool beginDisplay(const ai_maker::DisplaySpec& value) override {
    if (!output_ok) return false;
    display = value; display_active = true; display_brightness = value.brightness; return true;
  }
  bool fillDisplay(uint16_t) override { ++display_writes; return output_ok && display_active; }
  bool textDisplay(int, int, const std::string&, uint16_t) override { ++display_writes; return output_ok && display_active; }
  bool rectDisplay(int, int, int, int, uint16_t, bool) override { ++display_writes; return output_ok && display_active; }
  bool lineDisplay(int, int, int, int, uint16_t) override { ++display_writes; return output_ok && display_active; }
  bool bitmapDisplay(int, int, int, int, const uint16_t*) override { ++display_writes; return output_ok && display_active; }
  bool brightnessDisplay(int percent) override {
    if (!output_ok || !display_active) return false;
    display_brightness = percent; return true;
  }
  bool rotationDisplay(int rotation) override {
    ++display_rotations;
    if (!output_ok || !display_active || rotation < 0 || rotation > 3) return false;
    display.rotation = rotation; ++display_writes; return true;
  }
  bool releaseDisplay() override { display_active = false; return true; }
  bool beginAudio(const ai_maker::AudioSpec& value) override {
    ++audio_begins;
    if (!output_ok || !audio_begin_ok) return false;
    audio_spec = value; audio_active = true;
    audio_capturing = audio_playing = false;
    return true;
  }
  bool startAudioCapture() override {
    ++audio_capture_starts;
    if (!output_ok || !audio_active || !audio_capture_ok) return false;
    audio_capturing = true; audio_sample_index = 0; return true;
  }
  size_t readAudio(uint8_t* data, size_t bytes) override {
    ++audio_reads;
    if (!output_ok || !audio_active || !audio_capturing || !audio_read_ok) return 0;
    const size_t count = audio_read_partial ? bytes - 2 : bytes;
    for (size_t i = 0; i < count; i += 2) {
      const auto sample = static_cast<int16_t>(static_cast<int>(audio_sample_index++ % 512) * 41 - 10000);
      const auto bits = static_cast<uint16_t>(sample);
      data[i] = static_cast<uint8_t>(bits & 255);
      data[i + 1] = static_cast<uint8_t>(bits >> 8);
    }
    return count;
  }
  bool startAudioPlayback() override {
    ++audio_play_starts;
    if (!output_ok || !audio_active || !audio_play_ok) return false;
    audio_playing = true; audio_written.clear(); return true;
  }
  size_t writeAudio(const uint8_t* data, size_t bytes) override {
    ++audio_writes;
    if (!output_ok || !audio_active || !audio_playing || !audio_write_ok) return 0;
    const size_t count = audio_write_partial ? bytes - 2 : bytes;
    audio_written.insert(audio_written.end(), data, data + count); return count;
  }
  bool finishAudioPlayback() override {
    ++audio_finishes;
    if (!output_ok || !audio_active || !audio_finish_ok) return false;
    audio_playing = false; return true;
  }
  bool stopAudioIO() override {
    ++audio_stops;
    if (!output_ok || !audio_stop_ok) return false;
    audio_capturing = audio_playing = false; return true;
  }
  bool releaseAudio() override {
    ++audio_releases;
    if (!output_ok || !audio_release_ok) return false;
    audio_active = audio_capturing = audio_playing = false; return true;
  }
};
