#ifdef AI_MAKER_UNIFIED_BOARD

#include "board_voice_gateway.h"
#include "board_voice_http.h"

#include <esp_crt_bundle.h>
#include <esp_heap_caps.h>
#include <esp_http_client.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include <algorithm>
#include <cstring>
#include <ctime>
#include <new>
#include <strings.h>
#include <type_traits>
#include <utility>

namespace ai_maker {
namespace {

constexpr size_t kJsonBytes = 16 * 1024;
constexpr size_t kDirectPcmBytes = 1440000;
constexpr size_t kTransferBlock = 2048;
constexpr int kRequestTimeoutMs = 8000;
constexpr int kGenerationHeadersTimeoutMs = 30000;
constexpr int64_t kRoundTimeoutUs = 90 * 1000 * 1000;
constexpr int64_t kMinimumEpoch = 1700000000;

using HttpClient = std::unique_ptr<std::remove_pointer_t<esp_http_client_handle_t>,
                                   decltype(&esp_http_client_cleanup)>;

void setTimeout(esp_http_client_handle_t client, const VoiceRequestBudget& budget,
                int inactivity_ms = kRequestTimeoutMs) {
  const int64_t remaining_ms = (budget.deadline_us - esp_timer_get_time()) / 1000;
  esp_http_client_set_timeout_ms(
      client, static_cast<int>(std::clamp(remaining_ms, int64_t{1}, static_cast<int64_t>(inactivity_ms))));
}

const char* ioFailure(const VoiceRequestBudget& budget) {
  const auto* stopped = budget.interruption();
  return stopped ? stopped : "GATEWAY_NETWORK";
}

struct Headers {
  explicit Headers(VoiceBodyKind kind) : kind(kind), sample_rate(kind != VoiceBodyKind::GatewayPcm) {}
  VoiceBodyKind kind;
  bool identity_encoding = true;
  bool valid_format = true;
  bool audio_type = false;
  bool sample_rate;
};

bool matchesMediaType(const char* value, const char* type) {
  size_t length = std::strcspn(value, ";");
  while (length && (value[length - 1] == ' ' || value[length - 1] == '\t')) --length;
  return length == std::strlen(type) && !strncasecmp(value, type, length);
}

esp_err_t readHeaders(esp_http_client_event_t* event) {
  if (event->event_id != HTTP_EVENT_ON_HEADER || !event->header_key || !event->header_value)
    return ESP_OK;
  auto& headers = *static_cast<Headers*>(event->user_data);
  const char* key = event->header_key;
  const char* value = event->header_value;
  if (!strcasecmp(key, "Content-Encoding"))
    headers.identity_encoding = headers.identity_encoding && !strcasecmp(value, "identity");
  else if (!strcasecmp(key, "Content-Type")) {
    headers.audio_type = headers.kind == VoiceBodyKind::GatewayPcm
        ? matchesMediaType(value, "audio/l16")
        : matchesMediaType(value, "audio/pcm") || matchesMediaType(value, "application/octet-stream");
  } else if (!strcasecmp(key, "X-Audio-Sample-Rate")) {
    const char* expected = headers.kind == VoiceBodyKind::DirectPcm ? "24000" : "16000";
    headers.sample_rate = !std::strcmp(value, expected);
  } else if ((!strcasecmp(key, "X-Audio-Channels") && std::strcmp(value, "1")) ||
             (!strcasecmp(key, "X-Audio-Bits") && std::strcmp(value, "16")) ||
             (!strcasecmp(key, "X-Audio-Byte-Order") && std::strcmp(value, "little")) ||
             (!strcasecmp(key, "X-Audio-Format") && std::strcmp(value, "pcm_s16le"))) {
    headers.valid_format = false;
  }
  return ESP_OK;
}

const char* httpFailure(int status) {
  if (status == 401 || status == 403) return "GATEWAY_CREDENTIALS";
  if (status == 402) return "GATEWAY_QUOTA";
  if (status == 429) return "GATEWAY_RATE_LIMITED";
  return "GATEWAY_HTTP";
}

bool headerSafe(std::string_view value) {
  return std::all_of(value.begin(), value.end(), [](unsigned char c) { return c >= 32 && c <= 126; });
}

bool httpsUrl(std::string_view url) {
  if (url.size() <= 8 || url.compare(0, 8, "https://") || !headerSafe(url) ||
      url.find_first_of(" #\\") != std::string_view::npos) return false;
  const auto end = url.find_first_of("/?", 8);
  const auto authority = url.substr(8, end == std::string_view::npos ? end : end - 8);
  return !authority.empty() && authority.find('@') == std::string_view::npos;
}

bool setHeaders(esp_http_client_handle_t client, const VoiceHttpRequest& request) {
  const bool bearer = request.auth_header == "Authorization";
  if ((!bearer && request.auth_header != "X-API-Key" && request.auth_header != "Api-Key") ||
      request.api_key.empty() || !headerSafe(request.api_key) ||
      !headerSafe(request.device_id) || !headerSafe(request.username)) return false;
  std::string value = bearer ? "Bearer " : "";
  value.append(request.api_key);
  const std::string header(request.auth_header), device(request.device_id), username(request.username);
  return esp_http_client_set_header(client, header.c_str(), value.c_str()) == ESP_OK &&
         esp_http_client_set_header(client, "Accept-Encoding", "identity") == ESP_OK &&
         (device.empty() || esp_http_client_set_header(client, "X-Device-ID", device.c_str()) == ESP_OK) &&
         (username.empty() || esp_http_client_set_header(client, "X-User-Name", username.c_str()) == ESP_OK) &&
         (request.content_type.empty() ||
          esp_http_client_set_header(client, "Content-Type", request.content_type.c_str()) == ESP_OK);
}

const char* writeRequest(esp_http_client_handle_t client, const VoiceHttpRequest& request,
                         size_t upload_size, const VoiceRequestBudget& budget) {
  if (const auto* stopped = budget.interruption()) return stopped;
  setTimeout(client, budget);
  // Open exactly once. A partial or uncertain POST is never submitted again.
  if (esp_http_client_open(client, static_cast<int>(upload_size)) != ESP_OK) return ioFailure(budget);
  for (const auto part : request.upload) {
    for (size_t used = 0; used < part.size();) {
      if (const auto* stopped = budget.interruption()) return stopped;
      setTimeout(client, budget);
      const auto bytes = static_cast<int>(std::min(kTransferBlock, part.size() - used));
      const int sent = esp_http_client_write(client, part.data() + used, bytes);
      if (sent <= 0 || sent > bytes) return ioFailure(budget);
      used += static_cast<size_t>(sent);
    }
  }
  return nullptr;
}

VoiceHttpResponse readBody(esp_http_client_handle_t client, const Headers& headers,
                            int64_t length, const VoiceRequestBudget& budget) {
  const bool audio = headers.kind != VoiceBodyKind::Json;
  const size_t limit = headers.kind == VoiceBodyKind::DirectPcm ? kDirectPcmBytes
                     : audio ? kMaxVoiceReplyBytes : kJsonBytes;
  const bool chunked = esp_http_client_is_chunked_response(client);
  if (!headers.identity_encoding ||
      (audio && (!headers.audio_type || !headers.sample_rate || !headers.valid_format)) ||
      length > static_cast<int64_t>(limit) || (!length && !chunked) || (audio && length % 2))
    return {{}, "GATEWAY_PROTOCOL"};
  const size_t capacity = length ? static_cast<size_t>(length) : limit;
  VoicePcm body = BoardVoiceGateway::allocate(capacity);
  if (!body.data) return {{}, "GATEWAY_MEMORY"};

  size_t used = 0;
  // Header parsing can already have cached the whole response.
  // Drain those bytes even when the HTTP parser reports complete.
  while (used < capacity || chunked) {
    if (const auto* stopped = budget.interruption()) return {{}, stopped};
    setTimeout(client, budget);
    // An extra read at the limit lets the HTTP parser see the final chunk marker.
    char extra = 0;
    const bool full = used == capacity;
    const auto bytes = full ? 1 : static_cast<int>(std::min(kTransferBlock, capacity - used));
    auto* target = full ? &extra : reinterpret_cast<char*>(body.data.get() + used);
    const int received = esp_http_client_read(client, target, bytes);
    if (received == -ESP_ERR_HTTP_EAGAIN) return {{}, "GATEWAY_TIMEOUT"};
    if (received < 0) return {{}, ioFailure(budget)};
    if (!received) break;
    if (full || received > bytes) return {{}, "GATEWAY_PROTOCOL"};
    used += static_cast<size_t>(received);
  }
  if (const auto* stopped = budget.interruption()) return {{}, stopped};
  if (!esp_http_client_is_complete_data_received(client) || !used ||
      (length && used != capacity) || (audio && used % 2)) return {{}, "GATEWAY_PROTOCOL"};
  body.size = used;
  return {std::move(body), nullptr};
}

VoiceHttpResponse gatewayRequest(const StandaloneVoiceConfig& config, const std::string& path,
                                  const VoiceRequestBudget& budget, bool audio,
                                  const VoicePcm* upload = nullptr) {
  VoiceHttpRequest request{};
  request.url = config.url + "/voice-api/v1" + path;
  request.api_key = config.api_key;
  request.device_id = config.device_id;
  request.username = config.username;
  request.response = audio ? VoiceBodyKind::GatewayPcm : VoiceBodyKind::Json;
  if (upload) {
    request.content_type = "audio/L16";
    request.upload[0] = {reinterpret_cast<const char*>(upload->data.get()), upload->size};
    request.status = 202;
  }
  return fetchVoiceHttps(request, budget);
}

VoiceGatewayResult dialogue(const StandaloneVoiceConfig& config, VoicePcm pcm,
                            const VoiceRequestBudget& budget) {
  std::string job_id;
  {
    const auto submitted = gatewayRequest(config, "/dialogue", budget, false, &pcm);
    pcm = {};
    if (submitted.error) return voiceFailure(submitted.error);
    JsonDocument document;
    if (!parseVoiceJson(submitted.body, document) || !readVoiceString(document["job_id"], job_id) ||
        job_id.size() != 32 || job_id.find_first_not_of("0123456789abcdef") != std::string::npos)
      return voiceFailure("GATEWAY_PROTOCOL");
  }

  const std::string task_path = "/jobs/" + job_id;
  VoiceGatewayResult result{};
  for (;;) {
    const auto job = gatewayRequest(config, task_path, budget, false);
    if (job.error) return voiceFailure(job.error);
    JsonDocument document;
    std::string status, returned_id;
    if (!parseVoiceJson(job.body, document) ||
        !readVoiceString(document["job_id"], returned_id) || returned_id != job_id ||
        !readVoiceString(document["status"], status))
      return voiceFailure("GATEWAY_PROTOCOL");

    if (status == "completed") {
      if (!readVoiceString(document["recognized_text"], result.recognized_text) ||
          !readVoiceString(document["answer_text"], result.answer_text) ||
          result.answer_text.find_first_not_of(" \t\r\n") == std::string::npos)
        return voiceFailure("GATEWAY_PROTOCOL");
      break;
    }
    if (status == "failed") return voiceFailure("GATEWAY_FAILED");
    if (status != "queued" && status != "transcribing" && status != "generating")
      return voiceFailure("GATEWAY_PROTOCOL");
    vTaskDelay(pdMS_TO_TICKS(400));
  }
  auto audio = gatewayRequest(config, task_path + "/audio", budget, true);
  if (audio.error) {
    result.state = VoiceGatewayState::Error;
    result.error = audio.error;
  } else {
    result.audio = std::move(audio.body);
    result.state = VoiceGatewayState::Complete;
  }
  return result;
}

}  // namespace

const char* VoiceRequestBudget::interruption() const {
  if (cancelled.load()) return "GATEWAY_CANCELLED";
  if (esp_timer_get_time() >= deadline_us) return "GATEWAY_TIMEOUT";
  return nullptr;
}

VoiceHttpResponse fetchVoiceHttps(const VoiceHttpRequest& request, const VoiceRequestBudget& budget) {
  if (const auto* stopped = budget.interruption()) return {{}, stopped};
  if (!httpsUrl(request.url)) return {{}, "GATEWAY_PROTOCOL"};
  size_t upload_size = 0;
  for (const auto part : request.upload) {
    if (part.size() > kMaxVoiceReplyBytes - upload_size) return {{}, "GATEWAY_PROTOCOL"};
    upload_size += part.size();
  }

  Headers headers(request.response);
  esp_http_client_config_t options{};
  options.url = request.url.c_str();
  options.method = upload_size ? HTTP_METHOD_POST : HTTP_METHOD_GET;
  options.transport_type = HTTP_TRANSPORT_OVER_SSL;
  options.crt_bundle_attach = esp_crt_bundle_attach;
  options.disable_auto_redirect = true;
  options.max_authorization_retries = -1;
  options.event_handler = readHeaders;
  options.user_data = &headers;
  options.timeout_ms = kRequestTimeoutMs;
  options.buffer_size = kTransferBlock;
  const HttpClient client(esp_http_client_init(&options), esp_http_client_cleanup);
  if (!client) return {{}, "GATEWAY_MEMORY"};
  const auto handle = client.get();
  if (!setHeaders(handle, request)) return {{}, "GATEWAY_CREDENTIALS"};
  if (const auto* error = writeRequest(handle, request, upload_size, budget)) return {{}, error};

  if (const auto* stopped = budget.interruption()) return {{}, stopped};
  setTimeout(handle, budget, request.wait_for_generation ? kGenerationHeadersTimeoutMs : kRequestTimeoutMs);
  const int64_t length = esp_http_client_fetch_headers(handle);
  if (const auto* stopped = budget.interruption()) return {{}, stopped};
  if (length < 0)
    return {{}, length == -ESP_ERR_HTTP_EAGAIN ? "GATEWAY_TIMEOUT" : ioFailure(budget)};
  const int status = esp_http_client_get_status_code(handle);
  if (status != request.status) return {{}, httpFailure(status)};
  return readBody(handle, headers, length, budget);
}

bool parseVoiceJson(const VoicePcm& body, JsonDocument& document) {
  return !deserializeJson(document, reinterpret_cast<const char*>(body.data.get()), body.size,
                          DeserializationOption::NestingLimit(12)) && document.is<JsonObject>();
}

bool readVoiceString(JsonVariantConst field, std::string& value) {
  const auto text = field.as<JsonString>();
  if (!text || std::memchr(text.c_str(), '\0', text.size())) return false;
  value.assign(text.c_str(), text.size());
  return true;
}

VoiceGatewayResult voiceFailure(const char* error) {
  VoiceGatewayResult result{};
  result.state = VoiceGatewayState::Error;
  result.error = error;
  return result;
}

struct BoardVoiceGateway::Request {
  BoardVoiceGateway& owner;
  StandaloneVoiceConfig config;
  VoicePcm capture;
};

VoicePcm BoardVoiceGateway::allocate(size_t bytes) {
  VoicePcm result{};
  if (!bytes || bytes > kDirectPcmBytes) return result;
  result.data.reset(static_cast<uint8_t*>(heap_caps_malloc(bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)));
  if (result.data) result.size = bytes;
  return result;
}

bool BoardVoiceGateway::start(const StandaloneVoiceConfig& config, VoicePcm pcm) {
  if (!pcm.data || !pcm.size || pcm.size > kMaxVoiceReplyBytes || pcm.size % 2 ||
      !httpsUrl(config.url) || config.api_key.empty()) return false;
  const std::lock_guard<std::mutex> lock(mutex_);
  if (running_ || result_.state != VoiceGatewayState::Idle) return false;
  auto* request = new (std::nothrow) Request{*this, config, std::move(pcm)};
  if (!request) return false;
  cancelled_.store(false);
  running_ = true;
  if (xTaskCreate(run, "voice_gateway", 10240, request, 1, nullptr) == pdPASS) return true;
  running_ = false;
  delete request;
  return false;
}

VoiceGatewayResult BoardVoiceGateway::takeResult() {
  const std::lock_guard<std::mutex> lock(mutex_);
  if (running_ && !cancelled_.load()) {
    VoiceGatewayResult waiting{};
    waiting.state = VoiceGatewayState::Waiting;
    return waiting;
  }
  auto result = std::move(result_);
  result_ = {};
  return result;
}

void BoardVoiceGateway::cancel() {
  const std::lock_guard<std::mutex> lock(mutex_);
  cancelled_.store(true);
  result_ = {};
}

void BoardVoiceGateway::run(void* argument) {
  {
    std::unique_ptr<Request> request(static_cast<Request*>(argument));
    auto& owner = request->owner;
    const VoiceRequestBudget budget{owner.cancelled_, esp_timer_get_time() + kRoundTimeoutUs};
    VoiceGatewayResult result{};
    if (std::time(nullptr) < kMinimumEpoch) {
      result = voiceFailure("CLOCK_NOT_SYNCED");
    } else if (request->config.protocol == "voice_gateway_v1") {
      result = dialogue(request->config, std::move(request->capture), budget);
    } else {
      result = runDirectVoice(request->config, std::move(request->capture), budget);
    }
    request.reset();  // Release capture and request data before reopening the mailbox.

    const std::lock_guard<std::mutex> lock(owner.mutex_);
    if (!owner.cancelled_.load()) owner.result_ = std::move(result);
    else result = {};
    owner.running_ = false;
  }
  vTaskDelete(nullptr);
}

}  // namespace ai_maker

#endif
