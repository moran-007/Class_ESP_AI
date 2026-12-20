#ifdef AI_MAKER_UNIFIED_BOARD

#include "board_voice_http.h"

#include <esp_random.h>
#include <cstdio>
#include <utility>

namespace ai_maker {
namespace {

void appendLittleEndian(std::string& bytes, uint32_t value, int width) {
  for (int index = 0; index < width; ++index) {
    bytes.push_back(static_cast<char>(value & 0xff));
    value >>= 8;
  }
}

void appendWavHeader(std::string& prefix, uint32_t bytes) {
  prefix += "RIFF";
  appendLittleEndian(prefix, 36 + bytes, 4);
  prefix += "WAVEfmt ";
  appendLittleEndian(prefix, 16, 4);  // PCM chunk length
  appendLittleEndian(prefix, 1, 2);   // Uncompressed PCM
  appendLittleEndian(prefix, 1, 2);   // Mono
  appendLittleEndian(prefix, kAudioSampleRate, 4);
  appendLittleEndian(prefix, kAudioSampleRate * 2, 4);
  appendLittleEndian(prefix, 2, 2);   // Block alignment
  appendLittleEndian(prefix, 16, 2); // Bits per sample
  prefix += "data";
  appendLittleEndian(prefix, bytes, 4);
}

VoiceHttpRequest speechRequest(const StandaloneVoiceConfig& config, const char* route) {
  const bool separate = !config.direct.speech_url.empty();
  VoiceHttpRequest request{};
  request.url = (separate ? config.direct.speech_url : config.url) + route;
  request.api_key = separate ? config.direct.speech_api_key : config.api_key;
  request.wait_for_generation = true;
  return request;
}

VoiceHttpResponse transcribe(const StandaloneVoiceConfig& config, const VoicePcm& capture,
                             const VoiceRequestBudget& budget) {
  char suffix[17]{};
  std::snprintf(suffix, sizeof(suffix), "%08lx%08lx",
                static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
  const std::string boundary = "AI-Maker-WAV-" + std::string(suffix);
  std::string prefix = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n" +
      config.direct.stt_model + "\r\n--" + boundary +
      "\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\njson\r\n--" + boundary +
      "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"recording.wav\"\r\n"
      "Content-Type: audio/wav\r\n\r\n";
  appendWavHeader(prefix, static_cast<uint32_t>(capture.size));
  const std::string trailer = "\r\n--" + boundary + "--\r\n";

  auto request = speechRequest(config, "/audio/transcriptions");
  request.content_type = "multipart/form-data; boundary=" + boundary;
  request.upload = {prefix, std::string_view(reinterpret_cast<const char*>(capture.data.get()), capture.size),
                    trailer};
  return fetchVoiceHttps(request, budget);
}

VoiceHttpResponse chat(const StandaloneVoiceConfig& config, const std::string& transcript,
                       const VoiceRequestBudget& budget, bool custom) {
  VoiceHttpRequest request{};
  request.url = custom ? config.url : config.url + "/chat/completions";
  request.api_key = config.api_key;
  request.username = config.username;
  request.content_type = "application/json";
  request.wait_for_generation = true;
  JsonDocument message;
  if (custom) {
    request.auth_header = config.direct.auth_header;
    message[config.direct.prompt_field] = transcript;
    if (!config.username.empty() && config.direct.prompt_field != "username")
      message["username"] = config.username;
  } else {
    message["model"] = config.direct.model;
    JsonObject turn = message["messages"].to<JsonArray>().add<JsonObject>();
    turn["role"] = "user";
    turn["content"] = transcript;
    message["stream"] = false;
  }
  if (message.overflowed()) return {{}, "GATEWAY_MEMORY"};
  std::string payload;
  serializeJson(message, payload);
  request.upload[0] = payload;
  return fetchVoiceHttps(request, budget);
}

JsonVariantConst selectReply(JsonVariantConst node, const std::string& path) {
  for (size_t start = 0; start < path.size();) {
    const auto end = path.find('.', start);
    const auto key = path.substr(start, end == std::string::npos ? end : end - start);
    if (key.empty()) return {};
    if (node.is<JsonArrayConst>()) {
      size_t index = 0;
      for (const char digit : key) {
        if (digit < '0' || digit > '9' || index >= 10000) return {};
        index = index * 10 + static_cast<unsigned>(digit - '0');
      }
      node = node[index];
    } else if (node.is<JsonObjectConst>()) {
      node = node[key];
    } else {
      return {};
    }
    if (end == std::string::npos) return node;
    start = end + 1;
  }
  return {};
}

VoiceHttpResponse synthesize(const StandaloneVoiceConfig& config, const std::string& answer,
                             const VoiceRequestBudget& budget) {
  JsonDocument message;
  message["model"] = config.direct.tts_model;
  message["voice"] = config.direct.tts_voice;
  message["input"] = answer;
  message["response_format"] = "pcm";
  if (message.overflowed()) return {{}, "GATEWAY_MEMORY"};
  std::string payload;
  serializeJson(message, payload);

  auto request = speechRequest(config, "/audio/speech");
  request.content_type = "application/json";
  request.upload[0] = payload;
  request.response = VoiceBodyKind::DirectPcm;
  return fetchVoiceHttps(request, budget);
}

int sampleAt(const uint8_t* pcm, size_t index) {
  const int bits = pcm[2 * index] | (static_cast<int>(pcm[2 * index + 1]) << 8);
  return bits & 0x8000 ? bits - 65536 : bits;
}

void resampleTo16k(VoicePcm& pcm) {
  // Three input samples at 24 kHz cover two 16 kHz output slots.
  // Weight each input by its overlap with the output slot and write in place.
  auto* data = pcm.data.get();
  const size_t source_samples = pcm.size / 2;
  const size_t samples = source_samples * 2 / 3;
  for (size_t index = 0; index < samples; ++index) {
    const size_t base = index * 3 / 2;
    const int first = sampleAt(data, base);
    const int second = sampleAt(data, base + 1);
    const auto sample = static_cast<uint16_t>(
        (index % 2 ? first + 2 * second : 2 * first + second) / 3);
    data[2 * index] = static_cast<uint8_t>(sample);
    data[2 * index + 1] = static_cast<uint8_t>(sample >> 8);
  }
  pcm.size = samples * 2;
}

bool nonBlank(const std::string& text) {
  return text.find_first_not_of(" \t\r\n") != std::string::npos;
}

}  // namespace

VoiceGatewayResult runDirectVoice(const StandaloneVoiceConfig& config, VoicePcm pcm,
                                  const VoiceRequestBudget& budget) {
  const bool custom = config.protocol == "custom_json";
  if ((!custom && config.protocol != "openai_compatible") ||
      (custom && config.direct.speech_url.empty())) return voiceFailure("GATEWAY_PROTOCOL");

  VoiceGatewayResult result{};
  {
    const auto response = transcribe(config, pcm, budget);
    pcm = {};
    if (response.error) return voiceFailure(response.error);
    JsonDocument transcript;
    if (!parseVoiceJson(response.body, transcript) ||
        !readVoiceString(transcript["text"], result.recognized_text) || !nonBlank(result.recognized_text))
      return voiceFailure("GATEWAY_PROTOCOL");
  }
  {
    const auto response = chat(config, result.recognized_text, budget, custom);
    if (response.error) return voiceFailure(response.error);
    JsonDocument reply;
    if (!parseVoiceJson(response.body, reply)) return voiceFailure("GATEWAY_PROTOCOL");
    JsonVariantConst value = custom
        ? selectReply(reply.as<JsonVariantConst>(), config.direct.reply_path)
        : reply["choices"][0]["message"]["content"].as<JsonVariantConst>();
    if (!readVoiceString(value, result.answer_text) || !nonBlank(result.answer_text))
      return voiceFailure("GATEWAY_PROTOCOL");
  }

  auto speech = synthesize(config, result.answer_text, budget);
  if (!speech.error) {
    resampleTo16k(speech.body);
    if (!speech.body.size || speech.body.size > kMaxVoiceReplyBytes) speech.error = "GATEWAY_PROTOCOL";
  }
  if (speech.error) {
    result.state = VoiceGatewayState::Error;
    result.error = speech.error;
  } else {
    result.audio = std::move(speech.body);
    result.state = VoiceGatewayState::Complete;
  }
  return result;
}

}  // namespace ai_maker

#endif
