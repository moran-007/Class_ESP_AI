#pragma once

#ifdef AI_MAKER_UNIFIED_BOARD

#include "voice_assistant_types.h"
#include <ArduinoJson.h>
#include <array>
#include <atomic>
#include <string_view>

namespace ai_maker {

enum class VoiceBodyKind { Json, GatewayPcm, DirectPcm };

struct VoiceRequestBudget {
  const std::atomic<bool>& cancelled;
  int64_t deadline_us;
  const char* interruption() const;
};

struct VoiceHttpRequest {
  std::string url;
  std::string_view api_key;
  std::string_view auth_header = "Authorization";
  std::string_view device_id;
  std::string_view username;
  std::string content_type;
  // Three spans let multipart audio upload its prefix, existing PCM and trailer.
  std::array<std::string_view, 3> upload{};
  VoiceBodyKind response = VoiceBodyKind::Json;
  int status = 200;
  bool wait_for_generation = false;
};

struct VoiceHttpResponse {
  VoicePcm body;
  const char* error = nullptr;
};

VoiceHttpResponse fetchVoiceHttps(const VoiceHttpRequest& request, const VoiceRequestBudget& budget);
bool parseVoiceJson(const VoicePcm& body, JsonDocument& document);
bool readVoiceString(JsonVariantConst field, std::string& value);
VoiceGatewayResult voiceFailure(const char* error);
VoiceGatewayResult runDirectVoice(const StandaloneVoiceConfig& config, VoicePcm pcm,
                                  const VoiceRequestBudget& budget);

}  // namespace ai_maker

#endif
