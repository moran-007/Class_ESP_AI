#pragma once
#include "esp_partition.h"
const esp_partition_t* esp_ota_get_running_partition();
esp_err_t esp_ota_set_boot_partition(const esp_partition_t*);
const esp_partition_t* esp_ota_get_boot_partition();
// No next-update, image-write or erase APIs are declared in these stubs. Using
// them would fail the host build instead of accidentally modifying a target.
