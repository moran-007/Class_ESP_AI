#pragma once
#include "device_core.h"
#include <array>
#include <atomic>

namespace ai_maker {

// One board-owned SNTP client. No PC time input, sleeps or blocking DNS here.
class BoardClock {
 public:
  ~BoardClock();
  bool configure(const ClockSpec& spec);
  bool requestSync();
  void service(bool connected);
  ClockSnapshot snapshot() const;

 private:
  ClockSpec spec_;
  std::array<char, 129> server_{};
  std::atomic<bool> connected_{false}, running_{false}, resolving_{false};
  bool requested_ = false, netif_ready_ = false;
  uint64_t last_attempt_ms_ = 0;
  static std::atomic<bool> synchronized_;
  static std::atomic<bool> pending_;
  static std::atomic<bool> accepting_;
  static std::atomic<uint32_t> generation_;
  void stop();
  void start();
};

}  // namespace ai_maker
