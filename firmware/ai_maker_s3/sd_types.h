#pragma once
#include <cstdint>
#include <string>

namespace ai_maker {

// Current PCB baseline: four-bit SDMMC, not SPI. CD is active LOW.
struct SdSpec {
  int clk = 1, cmd = 8, d0 = 13, d1 = 2, d2 = 9, d3 = 12, cd = 5;
  int frequency_khz = 20000;
  int bus_width = 4;
};

constexpr SdSpec camSdSpec() { return {39, 38, 40, -1, -1, -1, -1, 10000, 1}; }

struct SdSnapshot {
  bool tested = false;
  int present = -1;  // -1: unknown (no CD line), 0: absent, 1: present.
  bool initialized = false;
  bool read_ok = false;
  bool cleanup_ok = true;
  bool filesystem_mounted = false;
  std::string card_type = "none";
  uint64_t capacity_bytes = 0;
  uint32_t sector_size = 0;
  uint32_t sector0_crc32 = 0;
  std::string error;
};

}  // namespace ai_maker
