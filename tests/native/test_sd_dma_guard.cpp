#include <cstddef>
#include <cstdint>
#include <iostream>
#include <stdexcept>
extern "C" bool __wrap_sdmmc_host_check_buffer_alignment(int, const void*, size_t);
namespace {
unsigned checks = 0, actual_calls = 0;
bool aligned = true;
void check(bool value, const char* why) { ++checks; if (!value) throw std::runtime_error(why); }
const void* at(uintptr_t value) { return reinterpret_cast<const void*>(value); }
}
bool esp_ptr_dma_capable(const void* pointer) { const auto address = reinterpret_cast<uintptr_t>(pointer); return address >= 0x1000 && address < 0x2000; }
extern "C" bool __real_sdmmc_host_check_buffer_alignment(int slot, const void*, size_t) { ++actual_calls; return slot == 1 && aligned; }
int main() {
  try {
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, nullptr, 1), "null rejected");
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, at(0x1000), 0), "empty rejected");
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, at(UINTPTR_MAX - 5), 7), "overflow rejected");
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, at(0x800), 4), "non DMA start rejected");
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, at(0x1fff), 2), "non DMA last byte rejected");
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, at(0x2000), 1), "RTC/other start rejected");
    check(actual_calls == 0, "bad memory never enters real alignment predicate");
    check(__wrap_sdmmc_host_check_buffer_alignment(1, at(0x1000), 512), "internal DMA sector accepted");
    check(__wrap_sdmmc_host_check_buffer_alignment(1, at(0x1fff), 1), "final accessible byte accepted");
    aligned = false;
    check(!__wrap_sdmmc_host_check_buffer_alignment(1, at(0x1001), 5), "SDK alignment rejection preserved");
    aligned = true;
    check(!__wrap_sdmmc_host_check_buffer_alignment(0, at(0x1000), 4), "slot forwarded");
    check(actual_calls == 4, "only valid memory forwarded");
    std::cout << "PASS " << checks << " SDMMC DMA address/alignment guard checks\n";
    return 0;
  } catch (const std::exception& e) { std::cerr << "FAIL DMA guard: " << e.what() << '\n'; return 1; }
}
