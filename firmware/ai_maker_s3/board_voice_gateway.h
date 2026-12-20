#pragma once

#ifdef AI_MAKER_UNIFIED_BOARD

#include "voice_assistant_types.h"
#include <atomic>
#include <mutex>

namespace ai_maker {

class BoardVoiceGateway {
 public:
  static VoicePcm allocate(size_t bytes);
  bool start(const StandaloneVoiceConfig& config, VoicePcm pcm);
  VoiceGatewayResult takeResult();
  void cancel();

 private:
  struct Request;
  static void run(void* argument);

  std::mutex mutex_;
  bool running_ = false;
  std::atomic<bool> cancelled_{false};
  VoiceGatewayResult result_{};
};

}  // namespace ai_maker

#endif
