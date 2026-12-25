#pragma once

#include "motion_types.h"
#include <esp_timer.h>
#include <mutex>

namespace ai_maker {

// GPIO direction and ownership are set by EspHardware before begin().
class BoardStepper {
 public:
  bool begin(const StepperSpec& spec);
  bool move(int steps);
  bool stop();
  bool end();
  StepperStatus status();

 private:
  static void onAlarm(void* context);
  void handleAlarm();
  bool scheduleNextAlarm();
  bool idlePins();
  bool stopLocked();
  void failMove();

  std::mutex mutex_;
  esp_timer_handle_t timer_ = nullptr;
  StepperSpec spec_{};
  StepperStatus status_{};
  int64_t scheduled_us_ = 0;
};

}  // namespace ai_maker
