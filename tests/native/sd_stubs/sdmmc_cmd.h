#pragma once
#include <driver/sdmmc_host.h>
#include <cstddef>
struct sdmmc_card_t {
  sdmmc_host_t host;
  struct { int capacity, sector_size; } csd;
  bool is_mem, is_mmc;
  uint32_t ocr;
};
esp_err_t sdmmc_card_init(const sdmmc_host_t*, sdmmc_card_t*);
esp_err_t sdmmc_read_sectors(sdmmc_card_t*, void*, size_t, size_t);
// Deliberately declared but not defined: a production write/erase dependency
// makes this read-only driver's test executable fail to link.
esp_err_t sdmmc_write_sectors(sdmmc_card_t*, const void*, size_t, size_t);
esp_err_t sdmmc_erase_sectors(sdmmc_card_t*, size_t, size_t);
