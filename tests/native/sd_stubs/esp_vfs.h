#pragma once
#include <esp_vfs_fat.h>
inline esp_err_t esp_vfs_unregister(const char*) {
  auto& api = sd_test_fat::api; ++api.vfs_unregisters;
  if (!api.vfs_registered) return ESP_ERR_INVALID_STATE;
  if (!api.vfs_unregister_ok) return ESP_FAIL;
  api.vfs_registered = false; return ESP_OK;
}
