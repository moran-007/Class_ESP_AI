#include "recovery_image.h"
#include <esp_ota_ops.h>
#include <esp_partition.h>
#include <mbedtls/sha256.h>
#include <array>
#include <cstring>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
constexpr size_t image_bytes = 1283712;
constexpr size_t chunk_bytes = 2048;
constexpr size_t chunk_count = (image_bytes + chunk_bytes - 1) / chunk_bytes;
constexpr std::array<uint8_t, 32> original_digest{{
  0xd4,0x6f,0x1b,0x3a,0xfb,0xa8,0x3b,0xa3,0x33,0xbc,0xe3,0xf9,0xd7,0x19,0xdc,0x2a,
  0x86,0x43,0x4a,0x47,0x97,0xcb,0x29,0x28,0xd4,0x5e,0x59,0xed,0x59,0x35,0x56,0x61}};
struct State {
  esp_partition_t recovery{ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_APP_OTA_1, 0x610000, 0x300000, "ota_1"};
  esp_partition_t factory{ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_APP_FACTORY, 0x10000, 0x300000, "factory"};
  esp_partition_t selection{ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_OTA, 0x910000, 0x2000, "otadata"};
  esp_partition_t other{ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_APP_OTA_0, 0x310000, 0x300000, "ota_0"};
  bool no_recovery = false, no_factory = false, no_selection = false, no_running = false;
  bool running_recovery = false, running_other = false, fail_starts = false, fail_finish = false;
  bool digest_matches = true, fail_set_boot = false, no_boot_readback = false, wrong_boot_readback = false;
  size_t fail_read_at = 0, fail_update_at = 0;
  size_t read_calls = 0, read_bytes = 0, largest_read = 0, last_read = 0;
  size_t init_calls = 0, starts_calls = 0, update_calls = 0, finish_calls = 0, free_calls = 0, hashed_bytes = 0;
  size_t set_boot_calls = 0, boot_readbacks = 0;
  std::vector<std::string> order;
} state;
void require(bool value, const char* why) { if (!value) throw std::runtime_error(why); }
void reset() { state = State{}; }
uint8_t imageByte(size_t offset) { return static_cast<uint8_t>((offset * 17 + offset / 251 + 3) & 0xff); }
void hashResourcesReleased() {
  require(state.init_calls == state.free_calls, "every SHA context is freed on success and failure");
}
void noSelection() {
  require(state.set_boot_calls == 0 && state.boot_readbacks == 0, "rejection cannot modify boot choice");
  hashResourcesReleased();
}
void completeHash() {
  require(state.read_bytes == image_bytes && state.hashed_bytes == image_bytes, "hash consumes the entire fixed BIN length");
  require(state.read_calls == chunk_count && state.update_calls == chunk_count, "one update for every contiguous read chunk");
  require(state.largest_read == chunk_bytes && state.last_read == image_bytes % chunk_bytes, "bounded streaming handles the final partial block");
  require(state.init_calls == 1 && state.starts_calls == 1 && state.finish_calls == 1 && state.free_calls == 1,
          "SHA lifecycle is completed exactly once");
}
void valid_layout_streams_the_full_original_image_without_selecting() {
  reset(); require(ai_maker::validateOriginalTeachingFirmware(), "known original image validates"); completeHash(); noSelection();
  reset(); state.running_other = true;
  require(ai_maker::validateOriginalTeachingFirmware(), "current work app may run from ota0"); completeHash(); noSelection();
}
void missing_partitions_or_running_image_reject_before_reading() {
  for (int missing = 0; missing < 4; ++missing) {
    reset();
    if (missing == 0) state.no_recovery = true;
    if (missing == 1) state.no_factory = true;
    if (missing == 2) state.no_selection = true;
    if (missing == 3) state.no_running = true;
    require(!ai_maker::validateOriginalTeachingFirmware(), "missing required partition rejects");
    require(!ai_maker::selectOriginalTeachingFirmware(), "select also rejects missing required partition");
    require(state.read_calls == 0 && state.init_calls == 0, "layout rejected before image reads or crypto"); noSelection();
  }
}
void every_fixed_layout_address_size_and_recovery_encryption_are_guarded() {
  for (int invalid = 0; invalid < 8; ++invalid) {
    reset();
    if (invalid == 0) state.recovery.address += 0x1000;
    if (invalid == 1) state.recovery.size -= 0x1000;
    if (invalid == 2) state.factory.address += 0x1000;
    if (invalid == 3) state.factory.size -= 0x1000;
    if (invalid == 4) state.selection.address = 0xe000;
    if (invalid == 5) state.selection.size = 0x1000;
    if (invalid == 6) state.recovery.encrypted = true;
    if (invalid == 7) state.running_recovery = true;
    require(!ai_maker::validateOriginalTeachingFirmware(), "fixed layout and active recovery slot guard rejects");
    require(!ai_maker::selectOriginalTeachingFirmware(), "selection uses the same guard");
    require(state.read_calls == 0 && state.init_calls == 0, "invalid layout never reads image"); noSelection();
  }
}
void hash_initialization_update_finish_and_read_faults_reject() {
  reset(); state.fail_starts = true;
  require(!ai_maker::selectOriginalTeachingFirmware(), "SHA starts failure rejects");
  require(state.read_calls == 0 && state.finish_calls == 0, "failed SHA initialization never reads or finishes"); noSelection();
  for (const size_t index : {size_t{1}, chunk_count / 2, chunk_count}) {
    reset(); state.fail_read_at = index;
    require(!ai_maker::selectOriginalTeachingFirmware(), "flash read failure rejects");
    require(state.read_calls == index && state.finish_calls == 0, "read failure stops immediately"); noSelection();
    reset(); state.fail_update_at = index;
    require(!ai_maker::selectOriginalTeachingFirmware(), "SHA update failure rejects");
    require(state.update_calls == index && state.finish_calls == 0, "hash update failure stops immediately"); noSelection();
  }
  reset(); state.fail_finish = true;
  require(!ai_maker::selectOriginalTeachingFirmware(), "SHA finish failure rejects");
  require(state.read_bytes == image_bytes && state.finish_calls == 1, "finish failure is reached after entire image"); noSelection();
}
void digest_mismatch_rejects_and_select_revalidates_after_prior_success() {
  reset(); state.digest_matches = false;
  require(!ai_maker::validateOriginalTeachingFirmware(), "different original digest rejects"); completeHash(); noSelection();
  reset(); require(ai_maker::validateOriginalTeachingFirmware(), "initial image validates");
  state.digest_matches = false;
  require(!ai_maker::selectOriginalTeachingFirmware(), "select must revalidate changed image instead of trusting earlier result");
  require(state.init_calls == 2 && state.finish_calls == 2 && state.read_bytes == image_bytes * 2, "selection performs a complete fresh verification"); noSelection();
  reset(); require(ai_maker::validateOriginalTeachingFirmware(), "initial fixed layout validates");
  state.selection.address = 0xe000;
  require(!ai_maker::selectOriginalTeachingFirmware(), "select must revalidate changed layout");
  require(state.init_calls == 1, "changed layout rejects before a second hash"); noSelection();
}
void only_verified_image_selects_and_readback_must_match() {
  reset(); require(ai_maker::selectOriginalTeachingFirmware(), "verified original can be selected"); completeHash();
  require(state.set_boot_calls == 1 && state.boot_readbacks == 1, "one select followed by one readback");
  require(state.order.size() >= 3 && state.order[state.order.size() - 3] == "free" &&
          state.order[state.order.size() - 2] == "set_boot" && state.order.back() == "get_boot", "boot choice follows successful verification");
  reset(); state.fail_set_boot = true;
  require(!ai_maker::selectOriginalTeachingFirmware(), "boot selector API failure rejects"); completeHash();
  require(state.set_boot_calls == 1 && state.boot_readbacks == 0, "failed selector is never confirmed as success");
  for (bool missing : {false, true}) {
    reset(); state.no_boot_readback = missing; state.wrong_boot_readback = !missing;
    require(!ai_maker::selectOriginalTeachingFirmware(), "missing or incorrect selected address rejects"); completeHash();
    require(state.set_boot_calls == 1 && state.boot_readbacks == 1, "readback verifies actual selection after write");
  }
}
}  // namespace

const esp_partition_t* esp_partition_find_first(esp_partition_type_t type, esp_partition_subtype_t subtype, const char* label) {
  require(label != nullptr, "every lookup has a fixed label");
  if (type == ESP_PARTITION_TYPE_APP && subtype == ESP_PARTITION_SUBTYPE_APP_OTA_1 && std::strcmp(label, "ota_1") == 0)
    return state.no_recovery ? nullptr : &state.recovery;
  if (type == ESP_PARTITION_TYPE_APP && subtype == ESP_PARTITION_SUBTYPE_APP_FACTORY && std::strcmp(label, "factory") == 0)
    return state.no_factory ? nullptr : &state.factory;
  if (type == ESP_PARTITION_TYPE_DATA && subtype == ESP_PARTITION_SUBTYPE_DATA_OTA && std::strcmp(label, "otadata") == 0)
    return state.no_selection ? nullptr : &state.selection;
  throw std::runtime_error("unexpected partition lookup (only exact recovery layout is allowed)");
}
const esp_partition_t* esp_ota_get_running_partition() {
  if (state.no_running) return nullptr;
  return state.running_recovery ? &state.recovery : state.running_other ? &state.other : &state.factory;
}
esp_err_t esp_partition_read(const esp_partition_t* partition, size_t offset, void* target, size_t length) {
  require(partition == &state.recovery, "only original recovery partition is read");
  require(offset == state.read_bytes % image_bytes && length > 0 && length <= chunk_bytes && offset + length <= image_bytes,
          "image reads are contiguous, bounded and never include trailing partition bytes");
  ++state.read_calls;
  if (state.fail_read_at == state.read_calls) return ESP_FAIL;
  auto* bytes = static_cast<uint8_t*>(target);
  for (size_t index = 0; index < length; ++index) bytes[index] = imageByte(offset + index);
  state.read_bytes += length;
  if (length > state.largest_read) state.largest_read = length;
  state.last_read = length; return ESP_OK;
}
esp_err_t esp_ota_set_boot_partition(const esp_partition_t* partition) {
  require(partition == &state.recovery && state.finish_calls > 0 && state.digest_matches,
          "only a successfully hashed original recovery image may be selected");
  ++state.set_boot_calls; state.order.push_back("set_boot");
  return state.fail_set_boot ? ESP_FAIL : ESP_OK;
}
const esp_partition_t* esp_ota_get_boot_partition() {
  ++state.boot_readbacks; state.order.push_back("get_boot");
  return state.no_boot_readback ? nullptr : state.wrong_boot_readback ? &state.factory : &state.recovery;
}
void mbedtls_sha256_init(mbedtls_sha256_context* context) {
  *context = {}; ++state.init_calls; state.order.push_back("init");
}
int mbedtls_sha256_starts(mbedtls_sha256_context* context, int is224) {
  require(is224 == 0, "SHA256 rather than SHA224 is selected");
  ++state.starts_calls; context->started = !state.fail_starts; return state.fail_starts ? -1 : 0;
}
int mbedtls_sha256_update(mbedtls_sha256_context* context, const unsigned char* input, size_t length) {
  require(context->started, "hash updates follow successful starts");
  ++state.update_calls;
  if (state.fail_update_at == state.update_calls) return -1;
  for (size_t index = 0; index < length; ++index)
    require(input[index] == imageByte(context->bytes + index), "SHA receives unchanged bytes from the raw flash stream");
  context->bytes += length; state.hashed_bytes += length; return 0;
}
int mbedtls_sha256_finish(mbedtls_sha256_context* context, unsigned char digest[32]) {
  require(context->started && context->bytes == image_bytes, "finish follows the entire BIN and no extra bytes");
  ++state.finish_calls;
  if (state.fail_finish) return -1;
  std::memcpy(digest, original_digest.data(), original_digest.size());
  if (!state.digest_matches) digest[0] ^= 1;
  return 0;
}
void mbedtls_sha256_free(mbedtls_sha256_context*) { ++state.free_calls; state.order.push_back("free"); }

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
    {"valid_layout_streams_the_full_original_image_without_selecting", valid_layout_streams_the_full_original_image_without_selecting},
    {"missing_partitions_or_running_image_reject_before_reading", missing_partitions_or_running_image_reject_before_reading},
    {"every_fixed_layout_address_size_and_recovery_encryption_are_guarded", every_fixed_layout_address_size_and_recovery_encryption_are_guarded},
    {"hash_initialization_update_finish_and_read_faults_reject", hash_initialization_update_finish_and_read_faults_reject},
    {"digest_mismatch_rejects_and_select_revalidates_after_prior_success", digest_mismatch_rejects_and_select_revalidates_after_prior_success},
    {"only_verified_image_selects_and_readback_must_match", only_verified_image_selects_and_readback_must_match}};
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cout << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " recovery-image groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
