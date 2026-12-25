#pragma once

#include "peripheral_types.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <driver/rmt_tx.h>

namespace ai_maker {

// One external RGB strip, used only by the firmware control task.
class BoardWs2812 {
 public:
  bool begin(int pin, size_t count, uint8_t brightness);
  bool write(const uint8_t* rgb, size_t count);
  bool end();

 private:
  bool send(const uint8_t* rgb);

  rmt_channel_handle_t channel_ = nullptr;
  rmt_encoder_handle_t encoder_ = nullptr;
  bool enabled_ = false;
  size_t count_ = 0;
  uint8_t brightness_ = 0;

  // Keep the payload alive even if a pending transaction outlasts the wait.
  std::array<rmt_symbol_word_t, kMaxWs2812Pixels * 24 + 2> symbols_{};
};

}  // namespace ai_maker
