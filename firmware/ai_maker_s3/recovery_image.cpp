#include "recovery_image.h"
#include <cstddef>
#include <cstdint>
#include <esp_ota_ops.h>
#include <esp_partition.h>
#include <mbedtls/sha256.h>
#include <cstring>

namespace ai_maker {
namespace {
constexpr size_t kOriginalBytes = 1283712;
constexpr uint8_t kOriginalSha256[32] = {
  0xd4,0x6f,0x1b,0x3a,0xfb,0xa8,0x3b,0xa3,0x33,0xbc,0xe3,0xf9,0xd7,0x19,0xdc,0x2a,
  0x86,0x43,0x4a,0x47,0x97,0xcb,0x29,0x28,0xd4,0x5e,0x59,0xed,0x59,0x35,0x56,0x61
};

const esp_partition_t* recoveryPartition() {
  const auto* partition = esp_partition_find_first(ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_APP_OTA_1, "ota_1");
  const auto* factory = esp_partition_find_first(ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_APP_FACTORY, "factory");
  const auto* selection = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_OTA, "otadata");
  const auto* running = esp_ota_get_running_partition();
  if (!partition || partition->address != 0x610000 || partition->size != 0x300000 || partition->encrypted ||
      !factory || factory->address != 0x10000 || factory->size != 0x300000 ||
      !selection || selection->address != 0x910000 || selection->size != 0x2000 ||
      !running || running->address == partition->address) return nullptr;
  return partition;
}

bool originalMatches(const esp_partition_t* partition) {
  if (!partition) return false;
  mbedtls_sha256_context context;
  mbedtls_sha256_init(&context);
  bool ok = mbedtls_sha256_starts(&context, 0) == 0;
  uint8_t buffer[2048], digest[32];
  for (size_t offset = 0; ok && offset < kOriginalBytes; offset += sizeof(buffer)) {
    const size_t remaining = kOriginalBytes - offset;
    const size_t bytes = remaining < sizeof(buffer) ? remaining : sizeof(buffer);
    ok = esp_partition_read(partition, offset, buffer, bytes) == ESP_OK &&
        mbedtls_sha256_update(&context, buffer, bytes) == 0;
  }
  if (ok) ok = mbedtls_sha256_finish(&context, digest) == 0;
  mbedtls_sha256_free(&context);
  return ok && std::memcmp(digest, kOriginalSha256, sizeof(digest)) == 0;
}
}  // namespace

bool validateOriginalTeachingFirmware() { return originalMatches(recoveryPartition()); }

bool selectOriginalTeachingFirmware() {
  const auto* partition = recoveryPartition();
  if (!originalMatches(partition) || esp_ota_set_boot_partition(partition) != ESP_OK) return false;
  const auto* selected = esp_ota_get_boot_partition();
  return selected && selected->address == partition->address;
}
}  // namespace ai_maker
