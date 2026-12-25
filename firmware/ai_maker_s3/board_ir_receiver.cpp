#include "board_ir_receiver.h"

#include <Arduino.h>
#include <driver/gpio.h>

#define NO_LED_FEEDBACK_CODE
#define EXCLUDE_EXOTIC_PROTOCOLS
#define EXCLUDE_UNIVERSAL_PROTOCOLS
#define IR_REMOTE_DISABLE_RECEIVE_COMPLETE_CALLBACK
// IRremote's global receiver calls pinModeFast(0, INPUT) during construction.
// GPIO0 belongs to the board's BOOT button, outside this adapter's pin ownership.
#define pinModeFast(pin, mode) do { if ((pin) != 0) pinMode((pin), (mode)); } while (false)
#include <IRremote.hpp>
#undef pinModeFast

namespace ai_maker {

bool BoardIrReceiver::begin(int pin) {
  if (s50usTimer != nullptr || pin <= 0 || !GPIO_IS_VALID_GPIO(pin)) return false;
  // Start every declaration without a partial frame or repeats from the old pin.
  IrReceiver.irparams.StateForISR = IR_REC_STATE_IDLE;
  IrReceiver.irparams.TickCounterForISR = 0;
  IrReceiver.decodedIRData = {};
  IrReceiver.lastDecodedProtocol = UNKNOWN;
  IrReceiver.lastDecodedAddress = 0;
  IrReceiver.lastDecodedCommand = 0;
  IrReceiver.repeatCount = 0;
  IrReceiver.begin(static_cast<uint_fast8_t>(pin), DISABLE_LED_FEEDBACK);
  active_ = s50usTimer != nullptr;
  return active_;
}

void BoardIrReceiver::tick() {
  if (!active_ || !IrReceiver.decode()) return;
  const auto decoded = IrReceiver.decodedIRData;
  IrReceiver.resume();
  if (decoded.protocol <= PULSE_DISTANCE ||
      (decoded.flags & (IRDATA_FLAGS_PARITY_FAILED | IRDATA_FLAGS_WAS_OVERFLOW))) return;
  if (size_ == frames_.size()) {
    head_ = (head_ + 1) % frames_.size();
    --size_;
  }
  const bool repeat = (decoded.flags & (IRDATA_FLAGS_IS_REPEAT | IRDATA_FLAGS_IS_AUTO_REPEAT)) != 0;
  frames_[(head_ + size_) % frames_.size()] = {
    getProtocolString(decoded.protocol), decoded.address, decoded.command, repeat,
  };
  ++size_;
}

bool BoardIrReceiver::read(IrFrame& frame) {
  if (size_ == 0) return false;
  frame = frames_[head_];
  head_ = (head_ + 1) % frames_.size();
  --size_;
  return true;
}

bool BoardIrReceiver::end() {
  if (active_) {
    IrReceiver.end();
    // In IRremote 4.7.1 end() stops the ESP32 timer but leaves it allocated.
    timerEnd(s50usTimer);
    s50usTimer = nullptr;
    active_ = false;
  }
  head_ = 0;
  size_ = 0;
  return true;
}

}  // namespace ai_maker
