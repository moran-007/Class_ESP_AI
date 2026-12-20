#pragma once

#include "audio_types.h"
#include <cstdlib>
#include <memory>

namespace ai_maker {

constexpr size_t kMaxVoiceSettingsBytes = 3072;
constexpr size_t kMaxVoiceReplyBytes = 960000;

struct VoiceDirectConfig {
  std::string model;
  std::string speech_url;
  std::string speech_api_key;
  std::string stt_model = "whisper-1";
  std::string tts_model = "tts-1";
  std::string tts_voice = "alloy";
  std::string auth_header = "Authorization";
  std::string prompt_field = "text";
  std::string reply_path = "answer";
};

struct StandaloneVoiceConfig {
  bool enabled = false;
  std::string url;
  std::string protocol = "voice_gateway_v1";
  std::string api_key;
  std::string username;
  std::string device_id;
  int button_pin = 2;
  int record_seconds = 4;
  AudioSpec audio;
  VoiceDirectConfig direct;
};

struct VoicePcmDeleter {
  void operator()(uint8_t* data) const { std::free(data); }
};

struct VoicePcm {
  std::unique_ptr<uint8_t, VoicePcmDeleter> data;
  size_t size = 0;
};

enum class VoiceGatewayState { Idle, Waiting, Complete, Error };

struct VoiceGatewayResult {
  VoiceGatewayState state = VoiceGatewayState::Idle;
  std::string recognized_text, answer_text;
  VoicePcm audio;
  const char* error = "";
};

}  // namespace ai_maker
