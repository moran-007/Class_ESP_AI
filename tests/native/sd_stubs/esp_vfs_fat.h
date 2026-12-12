#pragma once
#include <driver/sdmmc_host.h>
#include <sdmmc_cmd.h>
#include <functional>
struct esp_vfs_fat_sdmmc_mount_config_t {
  bool format_if_mount_failed = false;
  int max_files = 0;
  size_t allocation_unit_size = 0;
  bool disk_status_check_enable = false;
};
namespace sd_test_fat {
struct Api {
  bool mount_ok = true, unmount_ok = true, vfs_unregister_ok = true;
  bool card_consumed = false, fat_registered = false, vfs_registered = false;
  bool partial_mount_failure = false;
  std::function<void()> after_mount_failure;
  unsigned mounts = 0, unmounts = 0, double_unmounts = 0;
  unsigned fat_unregisters = 0, vfs_unregisters = 0;
  esp_vfs_fat_sdmmc_mount_config_t config;
  sdmmc_host_t host{};
  sdmmc_slot_config_t slot{};
  sdmmc_card_t card{};
};
inline Api api;
}
inline esp_err_t esp_vfs_fat_sdmmc_mount(const char*, const sdmmc_host_t* host,
    const sdmmc_slot_config_t* slot, const esp_vfs_fat_sdmmc_mount_config_t* config, sdmmc_card_t** card) {
  auto& api = sd_test_fat::api; ++api.mounts; api.config = *config; api.host = *host; api.slot = *slot;
  if (!api.mount_ok) return ESP_FAIL;
  if (sdmmc_host_init() != ESP_OK) return ESP_FAIL;
  if (sdmmc_host_init_slot(host->slot, slot) != ESP_OK || sdmmc_card_init(host, &api.card) != ESP_OK) {
    sdmmc_host_deinit(); return ESP_FAIL;
  }
  if (api.partial_mount_failure) {
    sdmmc_host_deinit();
    if (api.after_mount_failure) api.after_mount_failure();
    return ESP_FAIL;
  }
  api.card.host = *host; api.card_consumed = false;
  api.fat_registered = api.vfs_registered = true;
  *card = &api.card; return ESP_OK;
}
inline esp_err_t esp_vfs_fat_sdcard_unmount(const char*, sdmmc_card_t*) {
  auto& api = sd_test_fat::api; ++api.unmounts;
  if (api.card_consumed) { ++api.double_unmounts; return ESP_FAIL; }
  // Mirror IDF: card/context are consumed, host deinit errors ignored,
  // then VFS unregister may fail after consuming the FAT context too.
  api.card_consumed = true; api.fat_registered = false;
  sdmmc_host_deinit();
  if (!api.unmount_ok) return ESP_FAIL;
  api.vfs_registered = false; return ESP_OK;
}
inline esp_err_t esp_vfs_fat_unregister_path(const char*) {
  auto& api = sd_test_fat::api; ++api.fat_unregisters;
  if (!api.fat_registered) return ESP_ERR_INVALID_STATE;
  api.fat_registered = false;
  if (!api.vfs_unregister_ok) return ESP_FAIL;
  api.vfs_registered = false; return ESP_OK;
}
