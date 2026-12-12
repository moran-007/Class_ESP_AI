// Exercises the actual one-shot driver with fault-injected IDF calls.
// No filesystem, physical card, NVS, serial port, or write API is used.
#include "board_sd.h"
#include <driver/gpio.h>
#include <driver/sdmmc_host.h>
#include <esp_heap_caps.h>
#include <sdmmc_cmd.h>
#include <algorithm>
#include <array>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#ifndef AI_MAKER_RGB_PIN
#define AI_MAKER_RGB_PIN 48
#endif

namespace {
struct Api {
  bool state_ok = true, external_host = false, host_live = false;
  bool detect_ok = true, host_ok = true, slot_ok = true, card_ok = true;
  bool allocation_ok = true, read_ok = true, deinit_ok = true, remove_on_read = false;
  int detect = 0, failed_reset_pin = -2;
  int host_calls = 0, slot_calls = 0, card_calls = 0, reads = 0;
  int allocations = 0, frees = 0, deinit_calls = 0;
  bool memory_card = true, mmc = false;
  uint32_t ocr = 1UL << 30;
  int sectors = 122140624, sector_size = 512;
  sdmmc_host_t host{};
  sdmmc_slot_config_t slot{};
  void* allocation = nullptr;
  std::vector<int> reset_attempts;
  std::vector<std::string> events;
} api;

void require(bool condition, const char* message) {
  if (!condition) throw std::runtime_error(message);
}
void reset() {
  require(!api.allocation, "previous DMA allocation leaked");
  api = {};
}
bool resetContains(int pin) {
  return std::find(api.reset_attempts.begin(), api.reset_attempts.end(), pin) != api.reset_attempts.end();
}
void allPinsReset(const ai_maker::SdSpec& spec) {
  for (int pin : {spec.clk, spec.cmd, spec.d0, spec.d1, spec.d2, spec.d3, spec.cd})
    if (pin >= 0) require(resetContains(pin), "configured pin was not reset");
}
void cleaned(const ai_maker::SdSnapshot& result) {
  require(result.cleanup_ok && !api.host_live && !api.allocation, "resources not cleaned");
  require(api.allocations == api.frees, "DMA allocation leaked");
}

void defaults_and_invalid_configurations() {
  reset();
  ai_maker::SdSnapshot empty;
  require(!empty.tested && empty.present == -1 && !empty.initialized && !empty.read_ok &&
      empty.cleanup_ok && empty.card_type == "none" && empty.error.empty(), "default snapshot");
  ai_maker::SdSpec s;
  require(s.clk == 1 && s.cmd == 8 && s.d0 == 13 && s.d1 == 2 && s.d2 == 9 &&
      s.d3 == 12 && s.cd == 5 && s.frequency_khz == 20000, "reference PCB mapping");
  ai_maker::BoardSd sd;
  require(sd.release() && api.events.empty(), "idle release must not reset unrelated pins");
  const auto invalid = [&](const ai_maker::SdSpec& value) {
    const auto result = sd.probe(value);
    require(result.tested && result.error == "SD_INVALID_CONFIG" && api.events.empty(),
        "invalid spec touched hardware");
  };
  s.cmd = s.clk; invalid(s);
  s = {}; s.cd = s.d3; invalid(s);
  for (int pin : {-2, -1, 0, 3, 19, 20, 22, 26, 37, 43, 44, 45, 46, 49, AI_MAKER_RGB_PIN}) {
    s = {}; s.clk = pin; invalid(s);
  }
  s = {}; s.cd = -2; invalid(s);
  for (int freq : {-1, 0, 399, 20001}) { s = {}; s.frequency_khz = freq; invalid(s); }
}

void successful_probe_is_bounded_and_releases_everything() {
  reset(); ai_maker::BoardSd sd; ai_maker::SdSpec s;
  const auto result = sd.probe(s);
  require(result.tested && result.present == 1 && result.initialized && result.read_ok &&
      result.error.empty() && result.card_type == "sd", "successful result fields");
  require(result.capacity_bytes == uint64_t{122140624} * 512 && result.capacity_bytes > 0xffffffffULL &&
      result.sector_size == 512 && result.sector0_crc32 == 0x1c613576U, "capacity/CRC must match exact read");
  require(api.host_calls == 1 && api.slot_calls == 1 && api.card_calls == 1 && api.reads == 1,
      "must perform one card initialization and one sector read");
  require(api.host.slot == 1 && api.host.max_freq_khz == 20000 &&
      api.host.flags == (SDMMC_HOST_FLAG_4BIT | SDMMC_HOST_FLAG_DEINIT_ARG), "four-bit 20MHz host");
  require(api.slot.clk == 1 && api.slot.cmd == 8 && api.slot.d0 == 13 && api.slot.d1 == 2 &&
      api.slot.d2 == 9 && api.slot.d3 == 12 && api.slot.width == 4 && api.slot.cd == -1 &&
      api.slot.wp == -1 && api.slot.d4 == -1 && api.slot.flags == 0, "slot uses only requested bus pins");
  const auto deinit = std::find(api.events.begin(), api.events.end(), "deinit");
  const auto gpio_reset = std::find(api.events.begin(), api.events.end(), "reset");
  require(deinit != api.events.end() && deinit < gpio_reset, "host must stop before GPIO reset");
  allPinsReset(s); cleaned(result);
  const auto count = api.events.size();
  require(sd.release() && count == api.events.size(), "successful cleanup must be idempotent");
}

void absent_card_never_starts_host() {
  reset(); api.detect = 1; ai_maker::BoardSd sd;
  const auto result = sd.probe({});
  require(result.present == 0 && result.error == "NO_CARD" && !result.initialized && !result.read_ok,
      "missing card report");
  require(api.host_calls == 0 && api.slot_calls == 0 && api.card_calls == 0 && api.reads == 0 &&
      api.allocations == 0 && api.deinit_calls == 0 && api.reset_attempts == std::vector<int>{5},
      "absent card must touch and clean only CD");
  cleaned(result);
}

void initialization_and_io_failures_are_visible() {
  for (int phase = 0; phase < 7; ++phase) {
    reset(); ai_maker::BoardSd sd;
    if (phase == 0) api.detect_ok = false;
    if (phase == 1) api.host_ok = false;
    if (phase == 2) api.slot_ok = false;
    if (phase == 3) api.card_ok = false;
    if (phase == 4) api.allocation_ok = false;
    if (phase == 5) api.read_ok = false;
    if (phase == 6) api.remove_on_read = true;
    const auto result = sd.probe({});
    const char* expected[] = {"SD_HOST_FAILED", "SD_HOST_FAILED", "SD_SLOT_FAILED", "SD_INIT_FAILED",
        "DMA_ALLOCATION_FAILED", "SD_READ_FAILED", "SD_READ_FAILED"};
    require(result.error == expected[phase] && !result.read_ok && result.sector0_crc32 == 0,
        "fault was not reported accurately");
    require(result.initialized == (phase >= 4), "initialization evidence must survive later read failure");
    if (phase < 2)
      require(api.reset_attempts == std::vector<int>{5} && api.deinit_calls == 0,
          "never clean bus pins/host before acquiring them");
    else allPinsReset({});
    if (phase < 5) require(api.reads == 0, "failed setup must not issue read");
    if (phase == 6) require(result.present == 0, "post-read CD must reflect removal");
    cleaned(result);
  }
}

void malformed_card_geometry_cannot_allocate_or_read() {
  for (int phase = 0; phase < 5; ++phase) {
    reset(); ai_maker::BoardSd sd;
    if (phase == 0) api.sectors = 0;
    if (phase == 1) api.sectors = -1;
    if (phase == 2) api.sector_size = 0;
    if (phase == 3) api.sector_size = 4096;
    if (phase == 4) api.memory_card = false;
    const auto result = sd.probe({});
    require(result.error == "SD_INIT_FAILED" && !result.initialized && api.allocations == 0 &&
        api.reads == 0, "invalid CSD must fail before bounded buffer/read");
    cleaned(result);
  }
}

void cleanup_failures_retain_ownership_and_retry() {
  reset(); ai_maker::BoardSd sd; api.deinit_ok = false;
  const auto result = sd.probe({});
  require(result.read_ok && !result.cleanup_ok && result.error == "SD_CLEANUP_FAILED" &&
      api.reset_attempts.empty() && api.host_live, "host cleanup failure must retain all GPIO");
  const int initial_host_calls = api.host_calls;
  const auto blocked = sd.probe({});
  require(!blocked.cleanup_ok && blocked.error == "SD_CLEANUP_FAILED" &&
      api.host_calls == initial_host_calls && api.reset_attempts.empty(), "cannot overwrite unreleased host");
  api.deinit_ok = true;
  require(sd.release() && !api.host_live, "host cleanup retry"); allPinsReset({});
  const auto count = api.events.size(); require(sd.release() && count == api.events.size(), "retry idempotence");

  reset(); api.failed_reset_pin = 8;
  const auto gpio_failure = sd.probe({});
  require(!gpio_failure.cleanup_ok && gpio_failure.error == "SD_CLEANUP_FAILED" && !api.host_live,
      "GPIO cleanup failure visible");
  api.reset_attempts.clear(); api.failed_reset_pin = -2;
  require(sd.release() && api.reset_attempts == std::vector<int>{8}, "retry only still-owned GPIO");

  reset(); api.detect = 1; api.failed_reset_pin = 5;
  const auto no_card = sd.probe({});
  require(no_card.error == "SD_CLEANUP_FAILED" && !no_card.cleanup_ok && api.host_calls == 0,
      "cleanup failure must override no-card diagnostic");
  api.failed_reset_pin = -2; require(sd.release(), "CD-only cleanup retry");
}

void external_host_is_never_claimed_or_stopped() {
  for (bool state_ok : {false, true}) {
    reset(); api.state_ok = state_ok; api.external_host = true;
    ai_maker::BoardSd sd;
    const auto result = sd.probe({});
    require(result.error == "SD_HOST_FAILED" && result.cleanup_ok && api.host_calls == 0 &&
        api.deinit_calls == 0 && api.reset_attempts.empty() && api.events == std::vector<std::string>{"state"},
        "preexisting host ownership must be untouched");
  }
}

void optional_cd_and_card_types() {
  for (int type = 0; type < 3; ++type) {
    reset(); ai_maker::BoardSd sd; ai_maker::SdSpec s;
    s.cd = -1; s.frequency_khz = 400; api.ocr = type == 0 ? 0 : 1UL << 30; api.mmc = type == 2;
    const auto result = sd.probe(s);
    const char* expected[] = {"sd", "sd", "mmc"};
    require(result.present == 1 && result.read_ok && result.card_type == expected[type] &&
        api.host.max_freq_khz == 400 && !resetContains(5) && api.reset_attempts.size() == 6,
        "optional detect/type/frequency");
    cleaned(result);
  }
  reset(); ai_maker::BoardSd sd; ai_maker::SdSpec s; s.cd = -1; api.card_ok = false;
  const auto unknown = sd.probe(s);
  require(unknown.present == -1 && unknown.error == "SD_INIT_FAILED", "no CD cannot assert physical absence");
  cleaned(unknown);

  reset(); s = {}; s.cd = -1; s.clk = 4; s.cmd = 6; s.d0 = 7;
  s.d1 = 10; s.d2 = 11; s.d3 = 14; s.frequency_khz = 10000;
  const auto remapped = sd.probe(s);
  require(remapped.read_ok && api.slot.clk == 4 && api.slot.cmd == 6 && api.slot.d0 == 7 &&
      api.slot.d1 == 10 && api.slot.d2 == 11 && api.slot.d3 == 14 &&
      api.host.max_freq_khz == 10000, "custom valid pin map must reach the real slot configuration");
  allPinsReset(s); cleaned(remapped);
}
}  // namespace

esp_err_t gpio_config(const gpio_config_t* config) {
  api.events.push_back("detect");
  require(config->pin_bit_mask == (1ULL << 5) && config->mode == GPIO_MODE_INPUT &&
      config->pull_up_en == GPIO_PULLUP_ENABLE && config->pull_down_en == GPIO_PULLDOWN_DISABLE &&
      config->intr_type == GPIO_INTR_DISABLE, "CD must be input with pullup and no interrupt");
  return api.detect_ok ? ESP_OK : ESP_FAIL;
}
int gpio_get_level(gpio_num_t pin) { require(pin == 5, "only CD sampled"); return api.detect; }
esp_err_t gpio_reset_pin(gpio_num_t pin) {
  require(!api.host_live, "reset while SDMMC still active");
  api.events.push_back("reset"); api.reset_attempts.push_back(pin);
  return pin == api.failed_reset_pin ? ESP_FAIL : ESP_OK;
}
esp_err_t sdmmc_host_get_state(sdmmc_host_state_t* state) {
  api.events.push_back("state");
  state->host_initialized = api.external_host || api.host_live;
  return api.state_ok ? ESP_OK : ESP_FAIL;
}
esp_err_t sdmmc_host_init() {
  ++api.host_calls; api.events.push_back("host");
  if (!api.host_ok) return ESP_FAIL;
  api.host_live = true; return ESP_OK;
}
esp_err_t sdmmc_host_init_slot(int slot, const sdmmc_slot_config_t* config) {
  require(api.host_live && slot == 1, "slot needs owned host");
  ++api.slot_calls; api.events.push_back("slot"); api.slot = *config;
  return api.slot_ok ? ESP_OK : ESP_FAIL;
}
esp_err_t sdmmc_host_deinit() {
  require(api.host_live && !api.external_host, "cannot deinit unowned host");
  ++api.deinit_calls; api.events.push_back("deinit");
  if (!api.deinit_ok) return ESP_FAIL;
  api.host_live = false; return ESP_OK;
}
esp_err_t sdmmc_card_init(const sdmmc_host_t* host, sdmmc_card_t* card) {
  require(api.host_live, "card initialization needs owned host");
  ++api.card_calls; api.events.push_back("card"); api.host = *host;
  if (!api.card_ok) return ESP_FAIL;
  card->csd.capacity = api.sectors; card->csd.sector_size = api.sector_size;
  card->ocr = api.ocr; card->is_mem = api.memory_card; card->is_mmc = api.mmc;
  return ESP_OK;
}
void* heap_caps_malloc(size_t bytes, uint32_t flags) {
  api.events.push_back("allocate");
  require(bytes == 512 && flags == (MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL), "sector buffer must be internal DMA");
  if (!api.allocation_ok) return nullptr;
  require(!api.allocation, "only one DMA buffer");
  api.allocation = std::malloc(bytes); require(api.allocation != nullptr, "test malloc failed");
  ++api.allocations; return api.allocation;
}
void heap_caps_free(void* buffer) {
  require(buffer && buffer == api.allocation, "free only owned DMA buffer");
  api.events.push_back("free"); ++api.frees; std::free(buffer); api.allocation = nullptr;
}
esp_err_t sdmmc_read_sectors(sdmmc_card_t*, void* target, size_t sector, size_t count) {
  require(api.host_live && target == api.allocation && sector == 0 && count == 1,
      "only read exactly sector zero into owned DMA buffer");
  ++api.reads; api.events.push_back("read");
  if (!api.read_ok) return ESP_FAIL;
  auto* bytes = static_cast<uint8_t*>(target);
  for (size_t i = 0; i < 512; ++i) bytes[i] = static_cast<uint8_t>(i);
  if (api.remove_on_read) api.detect = 1;
  return ESP_OK;
}

int main() {
  int failures = 0;
  for (const auto& test : std::vector<std::pair<const char*, std::function<void()>>>{
      {"defaults_and_invalid_configurations", defaults_and_invalid_configurations},
      {"successful_probe_is_bounded_and_releases_everything", successful_probe_is_bounded_and_releases_everything},
      {"absent_card_never_starts_host", absent_card_never_starts_host},
      {"initialization_and_io_failures_are_visible", initialization_and_io_failures_are_visible},
      {"malformed_card_geometry_cannot_allocate_or_read", malformed_card_geometry_cannot_allocate_or_read},
      {"cleanup_failures_retain_ownership_and_retry", cleanup_failures_retain_ownership_and_retry},
      {"external_host_is_never_claimed_or_stopped", external_host_is_never_claimed_or_stopped},
      {"optional_cd_and_card_types", optional_cd_and_card_types}}) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cerr << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << "8 SDMMC HAL groups, " << failures << " failures; no write/erase APIs linked\n";
  return failures ? 1 : 0;
}
