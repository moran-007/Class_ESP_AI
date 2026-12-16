#pragma once
#include "gpio.h"
#include <cstdint>
constexpr uint32_t SDMMC_HOST_FLAG_1BIT = 1, SDMMC_HOST_FLAG_4BIT = 2, SDMMC_HOST_FLAG_DEINIT_ARG = 32;
struct sdmmc_command_t {};
struct sdmmc_host_t {
  uint32_t flags;
  int slot, max_freq_khz;
  esp_err_t (*do_transaction)(int, sdmmc_command_t*);
};
struct sdmmc_slot_config_t {
  gpio_num_t clk, cmd, d0, d1, d2, d3, d4, d5, d6, d7, cd, wp;
  uint8_t width;
  uint32_t flags;
};
struct sdmmc_host_state_t { bool host_initialized; int num_of_init_slots; };
#define SDMMC_HOST_DEFAULT() sdmmc_host_t{2, 1, 20000, nullptr}
#define SDMMC_SLOT_CONFIG_DEFAULT() sdmmc_slot_config_t{}
esp_err_t sdmmc_host_init();
esp_err_t sdmmc_host_init_slot(int, const sdmmc_slot_config_t*);
esp_err_t sdmmc_host_deinit();
esp_err_t sdmmc_host_get_state(sdmmc_host_state_t*);
