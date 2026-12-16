#include "board_sd.h"
#include <driver/gpio.h>
#include <driver/sdmmc_host.h>
#include <esp_heap_caps.h>
#include <sdmmc_cmd.h>
#include <cstddef>

#ifndef AI_MAKER_RGB_PIN
#define AI_MAKER_RGB_PIN 48
#endif

namespace ai_maker {
namespace {
constexpr size_t kSectorBytes = 512;

bool validPin(int pin) {
  const bool exists = (pin >= 0 && pin <= 21) || (pin >= 26 && pin <= 48);
  const bool reserved = pin == 0 || pin == 3 || pin == 19 || pin == 20 ||
      (pin >= 26 && pin <= 37) || pin == 43 || pin == 44 || pin == 45 ||
      pin == 46 || pin == AI_MAKER_RGB_PIN;
  return exists && !reserved;
}

bool valid(const SdSpec& spec) {
  if (spec.frequency_khz < 400 || spec.frequency_khz > 20000) return false;
  if (spec.bus_width == 1) {
    const auto onboard = camSdSpec();
    return spec.clk == onboard.clk && spec.cmd == onboard.cmd && spec.d0 == onboard.d0 &&
           spec.d1 == -1 && spec.d2 == -1 && spec.d3 == -1 && spec.cd == -1;
  }
  if (spec.bus_width != 4) return false;
  const int pins[] = {spec.clk, spec.cmd, spec.d0, spec.d1, spec.d2, spec.d3, spec.cd};
  for (size_t i = 0; i < 7; ++i) {
    if (i == 6 && pins[i] == -1) continue;
    if (!validPin(pins[i])) return false;
    for (size_t j = 0; j < i; ++j) if (pins[i] == pins[j]) return false;
  }
  return true;
}

uint32_t crc32(const uint8_t* bytes, size_t count) {
  uint32_t crc = 0xffffffffU;
  for (size_t i = 0; i < count; ++i) {
    crc ^= bytes[i];
    for (unsigned bit = 0; bit < 8; ++bit)
      crc = (crc >> 1) ^ ((crc & 1U) ? 0xedb88320U : 0U);
  }
  return crc ^ 0xffffffffU;
}
}  // namespace

BoardSd::~BoardSd() { release(); }

bool BoardSd::release() {
  if (!releaseFiles()) return false;
  // Never disconnect pins from a host whose deinitialization failed.
  if (host_owned_) {
    if (sdmmc_host_deinit() != ESP_OK) return false;
    host_owned_ = false;
  }
  bool ok = true;
  for (int& pin : owned_pins_) if (pin >= 0) {
    if (gpio_reset_pin(static_cast<gpio_num_t>(pin)) == ESP_OK) pin = -1;
    else ok = false;
  }
  return ok;
}

SdSnapshot BoardSd::probe(const SdSpec& spec) {
  SdSnapshot result;
  result.tested = true;
  if (!release()) {
    result.cleanup_ok = false;
    result.error = "SD_CLEANUP_FAILED";
    return result;
  }
  if (!valid(spec)) { result.error = "SD_INVALID_CONFIG"; return result; }

  // SDMMC is global. Do not claim or deinitialize another driver's host.
  sdmmc_host_state_t state{};
  if (sdmmc_host_get_state(&state) != ESP_OK || state.host_initialized) {
    result.error = "SD_HOST_FAILED";
    return result;
  }

  const auto finish = [&]() {
    result.cleanup_ok = release();
    if (!result.cleanup_ok) result.error = "SD_CLEANUP_FAILED";
    return result;
  };
  if (spec.cd >= 0) {
    gpio_config_t detect{};
    detect.pin_bit_mask = uint64_t{1} << spec.cd;
    detect.mode = GPIO_MODE_INPUT;
    detect.pull_up_en = GPIO_PULLUP_ENABLE;
    detect.pull_down_en = GPIO_PULLDOWN_DISABLE;
    detect.intr_type = GPIO_INTR_DISABLE;
    // The attempted configuration may partially change this pin on failure.
    owned_pins_[6] = spec.cd;
    if (gpio_config(&detect) != ESP_OK) {
      result.error = "SD_HOST_FAILED";
      return finish();
    }
    result.present = gpio_get_level(static_cast<gpio_num_t>(spec.cd)) == 0 ? 1 : 0;
    if (result.present == 0) { result.error = "NO_CARD"; return finish(); }
  }

  if (sdmmc_host_init() != ESP_OK) {
    result.error = "SD_HOST_FAILED";
    return finish();
  }
  host_owned_ = true;
  sdmmc_host_t host = SDMMC_HOST_DEFAULT();
  host.flags = (spec.bus_width == 1 ? SDMMC_HOST_FLAG_1BIT : SDMMC_HOST_FLAG_4BIT) |
               SDMMC_HOST_FLAG_DEINIT_ARG;
  host.max_freq_khz = spec.frequency_khz;
  sdmmc_slot_config_t slot = SDMMC_SLOT_CONFIG_DEFAULT();
  slot.clk = static_cast<gpio_num_t>(spec.clk);
  slot.cmd = static_cast<gpio_num_t>(spec.cmd);
  slot.d0 = static_cast<gpio_num_t>(spec.d0);
  slot.d1 = static_cast<gpio_num_t>(spec.d1);
  slot.d2 = static_cast<gpio_num_t>(spec.d2);
  slot.d3 = static_cast<gpio_num_t>(spec.d3);
  slot.d4 = slot.d5 = slot.d6 = slot.d7 = static_cast<gpio_num_t>(-1);
  slot.cd = slot.wp = static_cast<gpio_num_t>(-1);
  slot.width = spec.bus_width;
  // Match the reference project's SD_MMC default slot flags. Do not change
  // bus pullups here; the separate active-LOW CD input was configured above.
  slot.flags = 0;
  // A failed slot initialization can still have changed some GPIO routes.
  owned_pins_[0] = spec.clk; owned_pins_[1] = spec.cmd;
  owned_pins_[2] = spec.d0; owned_pins_[3] = spec.d1;
  owned_pins_[4] = spec.d2; owned_pins_[5] = spec.d3;
  if (sdmmc_host_init_slot(host.slot, &slot) != ESP_OK) {
    result.error = "SD_SLOT_FAILED";
    return finish();
  }

  sdmmc_card_t card{};
  if (sdmmc_card_init(&host, &card) != ESP_OK || !card.is_mem ||
      card.csd.capacity <= 0 || card.csd.sector_size != static_cast<int>(kSectorBytes)) {
    result.error = "SD_INIT_FAILED";
    return finish();
  }
  result.present = 1;
  result.initialized = true;
  result.sector_size = static_cast<uint32_t>(card.csd.sector_size);
  result.capacity_bytes = static_cast<uint64_t>(card.csd.capacity) * result.sector_size;
  result.card_type = card.is_mmc ? "mmc" : "sd";
  auto* sector = static_cast<uint8_t*>(heap_caps_malloc(kSectorBytes, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL));
  if (!sector) {
    result.error = "DMA_ALLOCATION_FAILED";
    return finish();
  }
  // No filesystem or partition parser, and no writes/erase/format calls.
  const bool read_ok = sdmmc_read_sectors(&card, sector, 0, 1) == ESP_OK;
  if (spec.cd >= 0)
    result.present = gpio_get_level(static_cast<gpio_num_t>(spec.cd)) == 0 ? 1 : 0;
  if (!read_ok || result.present == 0) {
    result.error = "SD_READ_FAILED";
  } else {
    result.read_ok = true;
    result.sector0_crc32 = crc32(sector, kSectorBytes);
  }
  heap_caps_free(sector);
  return finish();
}

}  // namespace ai_maker
