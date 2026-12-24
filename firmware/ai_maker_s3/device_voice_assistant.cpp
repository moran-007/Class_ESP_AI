#include "device_core.h"

#include <algorithm>
#include <cstring>
#include <utility>

namespace ai_maker {
namespace {

constexpr uint32_t kButtonDebounceMs = 35;
constexpr uint32_t kHardwareRetryMs = 1000;
constexpr int64_t kTlsMinimumEpoch = 1700000000;

bool integer(JsonVariantConst value) { return value.is<int>() && !value.is<bool>(); }
bool digit(char c) { return c >= '0' && c <= '9'; }
bool letter(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
bool alnum(char c) { return letter(c) || digit(c); }

bool readString(JsonVariantConst value, std::string& out, size_t limit, bool optional = false) {
  if (!value.is<const char*>()) return false;
  const auto text = value.as<JsonString>();
  if (text.size() > limit || (!optional && text.size() == 0) ||
      std::strlen(text.c_str()) != text.size()) return false;
  out.assign(text.c_str(), text.size());
  return true;
}

bool validKey(const std::string& value) {
  return !value.empty() && std::all_of(value.begin(), value.end(), [](unsigned char c) {
    return c >= 33 && c <= 126;
  });
}

bool validIdentity(const std::string& value, bool username) {
  return (username || value.empty() || value.size() >= 3) &&
      std::all_of(value.begin(), value.end(), [username](char c) {
        return alnum(c) || c == '_' || c == '.' || c == ':' || c == '-' || (username && c == '@');
      });
}

bool identifier(const std::string& value) {
  return !value.empty() && (letter(value[0]) || value[0] == '_') &&
      std::all_of(value.begin(), value.end(), [](char c) { return alnum(c) || c == '_'; });
}

bool validModel(const std::string& value) {
  return !value.empty() && std::all_of(value.begin(), value.end(), [](char c) {
    return alnum(c) || c == '.' || c == '_' || c == '-' || c == '/' || c == ':';
  });
}

bool validReplyPath(const std::string& path) {
  for (size_t pos = 0; pos < path.size();) {
    const size_t separator = path.find('.', pos);
    const auto key = path.substr(pos, separator == std::string::npos ? separator : separator - pos);
    if (!identifier(key) &&
        (key.empty() || key.size() > 5 || !std::all_of(key.begin(), key.end(), digit))) return false;
    if (separator == std::string::npos) return true;
    pos = separator + 1;
  }
  return false;
}

bool validHttpsUrl(const std::string& url, bool path_allowed, bool exact_path = false) {
  constexpr size_t scheme_size = 8;  // "https://"
  if (url.compare(0, scheme_size, "https://") != 0) return false;
  const size_t path_at = url.find('/', scheme_size);
  if (path_at != std::string::npos && !path_allowed) return false;
  const auto authority = url.substr(scheme_size, path_at == std::string::npos ? path_at : path_at - scheme_size);
  const size_t colon = authority.find(':');
  const auto host = authority.substr(0, colon);
  if (host.empty() || host.back() == '.') return false;
  for (size_t pos = 0; pos < host.size();) {
    const size_t dot = host.find('.', pos);
    const auto label = host.substr(pos, dot == std::string::npos ? dot : dot - pos);
    if (label.empty() || label.size() > 63 || !alnum(label.front()) || !alnum(label.back()) ||
        !std::all_of(label.begin(), label.end(), [](char c) { return alnum(c) || c == '-'; })) return false;
    if (dot == std::string::npos) break;
    pos = dot + 1;
  }
  if (colon != std::string::npos) {
    const auto port = authority.substr(colon + 1);
    if (port.empty() || port.size() > 5 || !std::all_of(port.begin(), port.end(), digit)) return false;
    unsigned number = 0;
    for (const char c : port) number = number * 10 + static_cast<unsigned>(c - '0');
    if (number == 0 || number > 65535) return false;
  }
  if (path_at == std::string::npos) return !exact_path;
  const auto path = url.substr(path_at);
  if (!exact_path && path.back() == '/') return false;
  if (!std::all_of(path.begin(), path.end(), [](char c) {
        return alnum(c) || c == '/' || c == '-' || c == '_' || c == '.' || c == '~';
      })) return false;
  for (size_t pos = 1; pos < path.size();) {
    const size_t slash = path.find('/', pos);
    const auto label = path.substr(pos, slash == std::string::npos ? slash : slash - pos);
    if (label.empty() || label == "." || label == "..") return false;
    if (slash == std::string::npos) break;
    pos = slash + 1;
  }
  return true;
}

bool parseAudio(JsonObjectConst obj, AudioSpec& out) {
  if (obj.size() != 7) return false;
  for (const char* key : {"bclk", "ws", "din", "dout", "sd", "volume"}) {
    if (!integer(obj[key])) return false;
  }
  std::string channel;
  if (!readString(obj["mic_channel"], channel, 5) || (channel != "left" && channel != "right")) return false;
  out.enabled = true;
  out.bclk = obj["bclk"]; out.ws = obj["ws"]; out.din = obj["din"]; out.dout = obj["dout"];
  out.sd = obj["sd"]; out.volume = obj["volume"]; out.mic_right = channel == "right";
  return out.sd >= -1 && out.volume >= 0 && out.volume <= 100;
}

std::array<int, 6> voicePins(const StandaloneVoiceConfig& spec) {
  return {spec.button_pin, spec.audio.bclk, spec.audio.ws, spec.audio.din, spec.audio.dout, spec.audio.sd};
}

bool parseDirect(JsonObjectConst obj, VoiceDirectConfig& out, bool custom) {
  if (obj.size() != 9 ||
      !readString(obj["model"], out.model, 128, custom) ||
      !readString(obj["speech_url"], out.speech_url, 255, !custom) ||
      !readString(obj["speech_api_key"], out.speech_api_key, 512, !custom) ||
      !readString(obj["stt_model"], out.stt_model, 128) ||
      !readString(obj["tts_model"], out.tts_model, 128) ||
      !readString(obj["tts_voice"], out.tts_voice, 64) ||
      !readString(obj["auth_header"], out.auth_header, 16) ||
      !readString(obj["prompt_field"], out.prompt_field, 64) ||
      !readString(obj["reply_path"], out.reply_path, 128)) return false;
  if (out.speech_url.empty() != out.speech_api_key.empty()) return false;
  if (!out.speech_url.empty() &&
      (!validHttpsUrl(out.speech_url, true) || !validKey(out.speech_api_key))) return false;
  if (!validModel(out.stt_model) || !validModel(out.tts_model) || !validModel(out.tts_voice)) return false;
  if (!custom) {
    return validModel(out.model) && out.auth_header == "Authorization" &&
        out.prompt_field == "text" && out.reply_path == "answer";
  }
  return out.model.empty() &&
      (out.auth_header == "Authorization" || out.auth_header == "X-API-Key" || out.auth_header == "Api-Key") &&
      identifier(out.prompt_field) && validReplyPath(out.reply_path);
}

bool parseSettings(JsonObjectConst obj, StandaloneVoiceConfig& out) {
  if (!obj["enabled"].is<bool>()) return false;
  if (!obj["enabled"].as<bool>()) return obj.size() == 1;
  out.enabled = true;
  if (!readString(obj["protocol"], out.protocol, 32) ||
      !readString(obj["url"], out.url, 255) ||
      !readString(obj["api_key"], out.api_key, 512) ||
      !readString(obj["username"], out.username, 64, true) ||
      !readString(obj["device_id"], out.device_id, 64, true) ||
      !integer(obj["button_pin"]) || !integer(obj["record_seconds"]) ||
      !parseAudio(obj["audio"].as<JsonObjectConst>(), out.audio)) return false;
  const bool gateway = out.protocol == "voice_gateway_v1";
  const bool custom = out.protocol == "custom_json";
  if (!gateway && !custom && out.protocol != "openai_compatible") return false;
  if (obj.size() != (gateway ? 9u : 10u) ||
      !validHttpsUrl(out.url, !gateway, custom) ||
      !validKey(out.api_key) || !validIdentity(out.username, true) ||
      !validIdentity(out.device_id, false) || (!gateway && !out.device_id.empty())) return false;

  out.button_pin = obj["button_pin"]; out.record_seconds = obj["record_seconds"];
  if (out.record_seconds < 1 || out.record_seconds > 10) return false;
  const auto pins = voicePins(out);
  for (size_t i = 0; i < pins.size(); ++i) {
    if (i == pins.size() - 1 && pins[i] == -1) continue;
    if (!DeviceCore::validPin(pins[i]) || std::find(pins.begin(), pins.begin() + i, pins[i]) != pins.begin() + i)
      return false;
  }
  return gateway || parseDirect(obj["direct"].as<JsonObjectConst>(), out.direct, custom);
}

void writeSettings(JsonObject obj, const StandaloneVoiceConfig& spec, bool for_storage) {
  obj["enabled"] = spec.enabled;
  if (!spec.enabled) return;
  obj["url"] = spec.url; obj["protocol"] = spec.protocol;
  obj["button_pin"] = spec.button_pin; obj["record_seconds"] = spec.record_seconds;
  auto audio = obj["audio"].to<JsonObject>();
  audio["bclk"] = spec.audio.bclk; audio["ws"] = spec.audio.ws; audio["din"] = spec.audio.din;
  audio["dout"] = spec.audio.dout; audio["sd"] = spec.audio.sd; audio["volume"] = spec.audio.volume;
  audio["mic_channel"] = spec.audio.mic_right ? "right" : "left";
  if (for_storage) {
    obj["api_key"] = spec.api_key; obj["username"] = spec.username; obj["device_id"] = spec.device_id;
  }
  if (spec.protocol == "voice_gateway_v1") return;
  auto direct = obj["direct"].to<JsonObject>();
  direct["model"] = spec.direct.model; direct["speech_url"] = spec.direct.speech_url;
  direct["stt_model"] = spec.direct.stt_model; direct["tts_model"] = spec.direct.tts_model;
  direct["tts_voice"] = spec.direct.tts_voice; direct["auth_header"] = spec.direct.auth_header;
  direct["prompt_field"] = spec.direct.prompt_field; direct["reply_path"] = spec.direct.reply_path;
  if (for_storage) direct["speech_api_key"] = spec.direct.speech_api_key;
}

std::string savedSettings(const StandaloneVoiceConfig& spec) {
  if (!spec.enabled) return {};
  JsonDocument document;
  writeSettings(document.to<JsonObject>(), spec, true);
  std::string result;
  serializeJson(document, result);
  return result;
}

void reject(JsonDocument& response, const char* code, const char* message) {
  response["ok"] = false; response["code"] = code; response["message"] = message;
  response.remove("data");
}

// Wrap on UTF-8 character boundaries. The panel uses a 16 pixel row and the
// built-in font has no glyphs wider than 12 pixels on this line.
std::string screenLines(const std::string& text, size_t columns, size_t rows) {
  std::string result;
  size_t column = 0;
  for (size_t offset = 0; offset < text.size() && rows;) {
    const auto c = static_cast<unsigned char>(text[offset]);
    if (c == '\n' || column >= columns) {
      if (--rows == 0) break;
      result += '\n'; column = 0;
    }
    if (c < 32 || c == 127) {
      ++offset;
      continue;
    }
    size_t length = c < 128 ? 1 : c >= 0xc2 && c <= 0xdf ? 2 :
        c >= 0xe0 && c <= 0xef ? 3 : c >= 0xf0 && c <= 0xf4 ? 4 : 0;
    if (length > text.size() - offset) length = 0;
    for (size_t i = 1; i < length; ++i) {
      if ((static_cast<unsigned char>(text[offset + i]) & 0xc0) != 0x80) {
        length = 0;
        break;
      }
    }
    if (length) result.append(text, offset, length);
    else result += '?';
    offset += length ? length : 1;
    ++column;
  }
  return result;
}

}  // namespace

bool DeviceCore::voicePaused() const {
  return maintenance_ || storage_fault_ || reset_pending_ || !session_.empty() || program_context_active_;
}

bool DeviceCore::voicePinsAvailable(const StandaloneVoiceConfig& spec) const {
  if (!saved_display_.enabled) return false;
  const auto& screen = saved_display_;
  const std::array<int, 6> display_pins{{screen.sck, screen.mosi, screen.cs, screen.dc, screen.rst, screen.backlight}};
  for (int pin : display_pins) {
    if (pin >= 0 && (pinReserved(pin) || wirelessIndicatorPin(pin) || peripheralForPin(pin))) return false;
  }
  const auto pins = voicePins(spec);
  for (size_t i = 0; i < pins.size(); ++i) {
    const int pin = pins[i];
    if (pin < 0) continue;  // Optional amplifier enable pin only.
    // The onboard BOOT switch can be read after start, but GPIO0 stays reserved
    // for every other use, including I2S and the general GPIO interfaces.
    const bool boot_button = i == 0 && pin == 0 && !activeCameraPin(pin) && !activeOnboardSdPin(pin);
    if ((pinReserved(pin) && !boot_button) || wirelessIndicatorPin(pin) || peripheralForPin(pin) ||
        std::find(display_pins.begin(), display_pins.end(), pin) != display_pins.end()) return false;
  }
  return true;
}

void DeviceCore::loadVoiceAssistant() {
  std::string stored;
  if (!hardware_.loadVoiceAssistant(stored)) {
    voice_error_ = "STORAGE_ERROR";
    return;
  }
  if (stored.empty()) return;
  JsonDocument document;
  StandaloneVoiceConfig next;
  if (stored.size() > kMaxVoiceSettingsBytes || stored.find('\0') != std::string::npos ||
      deserializeJson(document, stored, DeserializationOption::NestingLimit(5)) ||
      !parseSettings(document.as<JsonObjectConst>(), next) || !next.enabled) {
    voice_error_ = "CONFIG_INVALID";
    return;
  }
  voice_config_ = std::move(next);
  program_boot_pending_ = false;
  if (hardware_.clockAvailable() && !clock_spec_.enabled && !applyEffectiveClock(clock_spec_))
    voice_error_ = "CLOCK_SETUP_FAILED";
}

void DeviceCore::dispatchVoiceAssistant(const std::string& op, JsonObjectConst args, JsonDocument& response) {
  if (!kUnifiedBoard)
    return reject(response, "UNSUPPORTED_CAPABILITY", "Standalone voice needs the unified firmware");
  if (op == "voice.assistant.status") {
    if (!args.isNull() && args.size()) return reject(response, "INVALID_ARGUMENT", "Status takes no arguments");
  } else {
    StandaloneVoiceConfig next;
    if (!parseSettings(args, next)) return reject(response, "CONFIG_INVALID", "Invalid standalone voice settings");
    if (next.enabled && (!voicePinsAvailable(next) || !hardware_.wifiAvailable())) {
      return reject(response, "RESOURCE_CONFLICT", "Save a TFT mapping and use free GPIOs and station Wi-Fi");
    }
    if (storage_fault_) return reject(response, "STORAGE_ERROR", "Resolve the storage fault before configuring voice");
    const std::string record = savedSettings(next);
    if (record.size() > kMaxVoiceSettingsBytes)
      return reject(response, "CONFIG_INVALID", "Voice settings exceed the storage limit");
    if (!hardware_.saveVoiceAssistant(record)) {
      const bool restored = hardware_.saveVoiceAssistant(savedSettings(voice_config_));
      voice_error_ = restored ? "STORAGE_ERROR" : "STORAGE_ROLLBACK_FAILED";
      if (!restored) storage_fault_ = true;
      return reject(response, "STORAGE_ERROR", "Could not save standalone voice settings");
    }
    const bool clock_changed = next.enabled != voice_config_.enabled && !clock_spec_.enabled;
    voice_config_ = std::move(next);
    voice_error_ = "";
    if (voice_config_.enabled) program_boot_pending_ = false;
    if (clock_changed && hardware_.clockAvailable() && !applyEffectiveClock(clock_spec_))
      voice_error_ = "CLOCK_SETUP_FAILED";
  }
  auto data = response["data"].as<JsonObject>();
  writeSettings(data, voice_config_, false);
  data["active"] = voice_active_;
  data["error"] = voice_error_;
  data["physical_verified"] = false;
  const char* state = "disabled";
  if (voice_config_.enabled) {
    if (voicePaused()) state = "paused";
    else if (!voice_active_ && *voice_error_) state = "error";
    else switch (voice_phase_) {
      case VoicePhase::Ready: state = wifi_ip_.empty() ? "waiting_wifi" : "ready"; break;
      case VoicePhase::WaitingWifi: state = "waiting_wifi"; break;
      case VoicePhase::WaitingClock: state = "waiting_clock"; break;
      case VoicePhase::Recording: state = "recording"; break;
      case VoicePhase::WaitingReply: state = "waiting_reply"; break;
      case VoicePhase::Playing: state = "playing"; break;
      case VoicePhase::Error: state = "error"; break;
    }
  }
  data["state"] = state;
}

void DeviceCore::stopVoiceAssistant() {
  if (!voice_active_) return;
  hardware_.cancelVoiceDialogue();
  voice_pcm_ = {};
  voice_offset_ = 0;
  voice_active_ = voice_button_armed_ = false;
  voice_button_raw_ = voice_button_stable_ = -1;
  voice_phase_ = VoicePhase::Ready;
  // stopOutputs() releases the screen, input GPIO and audio in its usual order.
}

bool DeviceCore::startVoiceAssistant(uint32_t now_ms) {
  if (*voice_error_ && static_cast<uint32_t>(now_ms - voice_retry_ms_) < kHardwareRetryMs) return false;
  voice_retry_ms_ = now_ms;
  const auto pins = voicePins(voice_config_);
  if (!voicePinsAvailable(voice_config_) ||
      std::any_of(pins.begin(), pins.end(), [this](int pin) { return pin > 0 && !pinOwner(pin).empty(); })) {
    voice_error_ = "RESOURCE_CONFLICT";
    return false;
  }
  std::string error;
  if (!claimSavedDisplay(error)) {
    voice_error_ = "DISPLAY_CONFLICT";
    return false;
  }
  display_driver_ok_ = hardware_.beginDisplay(display_);
  display_active_ = display_driver_ok_;
  if (!display_driver_ok_) {
    voice_error_ = "DISPLAY_FAILED";
    return false;
  }
  const int pin = voice_config_.button_pin;
  if (!hardware_.configurePin(pin, PinMode::InputPullup)) {
    display_driver_ok_ = hardware_.releaseDisplay();
    display_active_ = !display_driver_ok_;
    voice_error_ = "BUTTON_FAILED";
    return false;
  }
  modes_[pin] = PinMode::InputPullup;
  voice_active_ = true;
  voice_error_ = "";
  voice_phase_ = wifi_ip_.empty() ? VoicePhase::WaitingWifi : VoicePhase::WaitingClock;
  drawVoiceText("语音助手", wifi_ip_.empty() ? "等待 Wi-Fi 连接" : "正在检查网络时间");
  return true;
}

bool DeviceCore::voiceButtonPressed(uint32_t now_ms) {
  const int level = hardware_.readDigital(voice_config_.button_pin);
  if (level != 0 && level != 1) return false;
  if (level != voice_button_raw_) {
    voice_button_raw_ = level; voice_button_since_ = now_ms;
    return false;
  }
  if (level == voice_button_stable_ || static_cast<uint32_t>(now_ms - voice_button_since_) < kButtonDebounceMs)
    return false;
  voice_button_stable_ = level;
  if (level == 1) {
    voice_button_armed_ = true;
    return false;
  }
  // Boot and resume both require a debounced release before accepting a press.
  return std::exchange(voice_button_armed_, false);
}

void DeviceCore::drawVoiceText(const std::string& title, const std::string& body) {
  if (!display_active_ || !display_driver_ok_) return;
  int width, height;
  displaySize(display_, width, height);
  const size_t columns = static_cast<size_t>((width - 16) / 12);
  const size_t rows = static_cast<size_t>((height - 32) / 16);
  const auto lines = screenLines(body, columns, rows);
  display_driver_ok_ = hardware_.fillDisplay(0) &&
      hardware_.textDisplay(8, 8, screenLines(title, columns, 1), 0x07ff) &&
      (lines.empty() || hardware_.textDisplay(8, 28, lines, 0xffff));
  if (!display_driver_ok_) voice_error_ = "DISPLAY_FAILED";
}

void DeviceCore::drawVoiceReply(const VoiceGatewayResult& reply, const std::string& title) {
  int width, height;
  displaySize(display_, width, height);
  const auto heard = screenLines("你：" + reply.recognized_text, static_cast<size_t>((width - 16) / 12), 3);
  drawVoiceText(title, heard + "\nAI：" + reply.answer_text);
}

void DeviceCore::finishVoiceRound(const char* error, const VoiceGatewayResult* reply) {
  voice_pcm_ = {}; voice_offset_ = 0;
  if (!releaseAudioDevice(true)) error = "AUDIO_CLEANUP_FAILED";
  voice_error_ = error;
  voice_phase_ = *error ? VoicePhase::Error : VoicePhase::Ready;
  if (reply && !reply->answer_text.empty()) drawVoiceReply(*reply, "AI 回复（未播报）");
  else if (*error) drawVoiceText("语音问答出错", error);
}

void DeviceCore::tickVoiceAssistant(uint32_t now_ms) {
  if (!voice_config_.enabled || voicePaused()) return;
  if (!voice_active_ && !startVoiceAssistant(now_ms)) return;
  if (!display_driver_ok_) {
    if (voice_phase_ != VoicePhase::Error) {
      hardware_.cancelVoiceDialogue();
      finishVoiceRound("DISPLAY_FAILED");
    }
    if (static_cast<uint32_t>(now_ms - voice_retry_ms_) < kHardwareRetryMs) return;
    voice_retry_ms_ = now_ms;
    display_driver_ok_ = hardware_.beginDisplay(display_);
    display_active_ = display_driver_ok_;
    if (display_active_) {
      voice_phase_ = VoicePhase::WaitingWifi;
      voice_error_ = audio_cleanup_fault_ ? "AUDIO_CLEANUP_FAILED" : "";
      drawVoiceText("语音助手", "正在检查网络");
    }
    return;
  }
  const bool pressed = voiceButtonPressed(now_ms);

  if (wifi_ip_.empty() && voice_phase_ != VoicePhase::Playing) {
    if (voice_phase_ != VoicePhase::WaitingWifi) {
      hardware_.cancelVoiceDialogue();
      finishVoiceRound();
      voice_phase_ = VoicePhase::WaitingWifi;
      drawVoiceText("语音助手", "等待 Wi-Fi 连接");
    }
    return;
  }
  const bool preparing = voice_phase_ == VoicePhase::WaitingWifi || voice_phase_ == VoicePhase::WaitingClock;
  if (preparing || voice_phase_ == VoicePhase::Ready || voice_phase_ == VoicePhase::Error) {
    if (!preparing && !pressed) return;
    if (hardware_.clockStatus().epoch < kTlsMinimumEpoch) {
      if (voice_phase_ != VoicePhase::WaitingClock) drawVoiceText("语音助手", "等待网络校时");
      voice_phase_ = VoicePhase::WaitingClock;
      return;
    }
    if (preparing) {
      voice_phase_ = VoicePhase::Ready;
      drawVoiceText("语音助手", "请按键提问");
    }
    if (!pressed) return;
    if (!releaseAudioDevice(true)) return finishVoiceRound("AUDIO_CLEANUP_FAILED");
    voice_pcm_ = hardware_.allocateVoicePcm(static_cast<size_t>(voice_config_.record_seconds) * kAudioSampleRate * 2);
    if (!voice_pcm_.data || voice_pcm_.size == 0) return finishVoiceRound("VOICE_MEMORY");
    audio_ = voice_config_.audio;
    audio_driver_ok_ = hardware_.beginAudio(audio_);
    if (!audio_driver_ok_) return finishVoiceRound("AUDIO_BEGIN_FAILED");
    audio_active_ = true;
    audio_recording_ = hardware_.startAudioCapture();
    if (!audio_recording_) return finishVoiceRound("AUDIO_RECORD_FAILED");
    voice_offset_ = 0;
    voice_error_ = "";
    voice_phase_ = VoicePhase::Recording;
    drawVoiceText("正在录音", "请说话");
    return;
  }

  if (voice_phase_ == VoicePhase::Recording) {
    const size_t count = std::min(kAudioChunkBytes, voice_pcm_.size - voice_offset_);
    if (hardware_.readAudio(voice_pcm_.data.get() + voice_offset_, count) != count)
      return finishVoiceRound("AUDIO_READ_FAILED");
    voice_offset_ += count;
    if (voice_offset_ != voice_pcm_.size) return;
    if (!hardware_.stopAudioIO()) return finishVoiceRound("AUDIO_STOP_FAILED");
    audio_recording_ = false;
    if (!hardware_.startVoiceDialogue(voice_config_, std::move(voice_pcm_)))
      return finishVoiceRound("GATEWAY_BUSY");
    voice_phase_ = VoicePhase::WaitingReply;
    drawVoiceText("正在问答", "等待服务器回复");
    return;
  }

  if (voice_phase_ == VoicePhase::WaitingReply) {
    auto reply = hardware_.takeVoiceDialogue();
    if (reply.state == VoiceGatewayState::Waiting) return;
    if (reply.state != VoiceGatewayState::Complete)
      return finishVoiceRound(reply.error && *reply.error ? reply.error : "GATEWAY_FAILED", &reply);
    if (!reply.audio.data || reply.audio.size < 2 || reply.audio.size > kMaxVoiceReplyBytes ||
        reply.audio.size % 2 || reply.answer_text.empty())
      return finishVoiceRound("GATEWAY_PROTOCOL", &reply);
    audio_playing_ = hardware_.startAudioPlayback();
    if (!audio_playing_) return finishVoiceRound("AUDIO_PLAY_FAILED", &reply);
    drawVoiceReply(reply, "AI 回复");
    voice_pcm_ = std::move(reply.audio);
    voice_offset_ = 0;
    voice_phase_ = VoicePhase::Playing;
    return;
  }

  const size_t count = std::min(kAudioChunkBytes, voice_pcm_.size - voice_offset_);
  if (hardware_.writeAudio(voice_pcm_.data.get() + voice_offset_, count) != count)
    return finishVoiceRound("AUDIO_WRITE_FAILED");
  voice_offset_ += count;
  if (voice_offset_ == voice_pcm_.size) {
    const bool finished = hardware_.finishAudioPlayback();
    audio_playing_ = false;
    finishVoiceRound(finished ? "" : "AUDIO_PLAY_FAILED");
  }
}

}  // namespace ai_maker
