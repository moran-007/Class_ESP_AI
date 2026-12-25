#pragma once

#include <array>
#include <cstddef>

#include "peripheral_types.h"

namespace ai_maker {

class BoardIrReceiver {
 public:
  bool begin(int pin);
  void tick();
  bool read(IrFrame& frame);
  bool end();

 private:
  std::array<IrFrame, 8> frames_{};
  std::size_t head_ = 0;
  std::size_t size_ = 0;
  bool active_ = false;
};

}  // namespace ai_maker
