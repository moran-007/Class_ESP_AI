#pragma once

namespace ai_maker {

struct StepperSpec {
  int step_pin = -1;
  int dir_pin = -1;
  int enable_pin = -1;
  bool enable_active_low = true;
  int max_speed = 400;
  int acceleration = 400;
};

enum class StepperPhase { Idle, Moving, Completed, Stopped, Fault };

struct StepperStatus {
  StepperPhase phase = StepperPhase::Idle;
  int requested_steps = 0;
  int emitted_steps = 0;
};

}  // namespace ai_maker
