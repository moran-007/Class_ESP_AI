#include <sdkconfig.h>
#include <esp_memory_utils.h>
#include <cstddef>
#include <cstdint>

#ifndef AI_MAKER_SD_DMA_GUARD
#error "Use firmware/build.ps1 to link the SDMMC DMA address guard"
#endif
#if !CONFIG_IDF_TARGET_ESP32S3
#error "Review DMA memory capabilities before using another target"
#endif

// The alignment-only IDF check may accept RTC fast RAM, which this DMA engine
// cannot access. Reject it so IDF uses its existing DMA bounce-buffer path.
extern "C" bool __real_sdmmc_host_check_buffer_alignment(int, const void*, size_t);
extern "C" bool __wrap_sdmmc_host_check_buffer_alignment(int slot, const void* data, size_t bytes) {
  if (!data || !bytes) return false;
  const auto first = reinterpret_cast<uintptr_t>(data);
  if (bytes - 1 > UINTPTR_MAX - first) return false;
  const auto* last = reinterpret_cast<const void*>(first + bytes - 1);
  if (!esp_ptr_dma_capable(data) || !esp_ptr_dma_capable(last)) return false;
  return __real_sdmmc_host_check_buffer_alignment(slot, data, bytes);
}
