#pragma once

#include <driver/pulse_cnt.h>

namespace ai_maker {

// The hardware adapter owns this counter for the lifetime of the board.
class BoardEncoder {
 public:
  BoardEncoder() = default;
  BoardEncoder(const BoardEncoder&) = delete;
  BoardEncoder& operator=(const BoardEncoder&) = delete;

  bool begin(int a, int b, int filter_ns);
  bool read(int& count);
  bool clear();
  bool end();

 private:
  pcnt_unit_handle_t unit_ = nullptr;
  pcnt_channel_handle_t channel_a_ = nullptr;
  pcnt_channel_handle_t channel_b_ = nullptr;
  bool enabled_ = false;
  bool running_ = false;
};

}  // namespace ai_maker
