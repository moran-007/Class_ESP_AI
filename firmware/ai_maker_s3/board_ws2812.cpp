#include "board_ws2812.h"
#include <driver/gpio.h>

namespace ai_maker {
namespace {

constexpr uint32_t kClockHz = 20'000'000;
constexpr uint16_t kBitTicks = 25;  // 1.25 us at 20 MHz.
constexpr uint16_t kResetTicks = 6'000;  // 300 us low to latch the frame.
constexpr int kTransmitTimeoutMs = 20;
constexpr std::array<size_t, 3> kGrbOrder{{1, 0, 2}};

}  // namespace

bool BoardWs2812::begin(int pin, size_t count, uint8_t brightness) {
  if (channel_ || encoder_ || !GPIO_IS_VALID_OUTPUT_GPIO(pin) || count == 0 || count > kMaxWs2812Pixels)
    return false;

  const rmt_copy_encoder_config_t encoder_config{};
  if (rmt_new_copy_encoder(&encoder_config, &encoder_) != ESP_OK) return false;
  rmt_tx_channel_config_t config{};
  config.gpio_num = static_cast<gpio_num_t>(pin);
  config.clk_src = RMT_CLK_SRC_DEFAULT;  // Same clock source as the built-in RGB channel.
  config.resolution_hz = kClockHz;
  config.mem_block_symbols = 1024;
  config.trans_queue_depth = 1;
  config.flags.with_dma = true;
  if (rmt_new_tx_channel(&config, &channel_) != ESP_OK || rmt_enable(channel_) != ESP_OK) return false;

  count_ = count;
  brightness_ = brightness;
  enabled_ = true;
  return send(nullptr);
}

bool BoardWs2812::write(const uint8_t* rgb, size_t count) {
  return enabled_ && rgb && count == count_ && send(rgb);
}

bool BoardWs2812::send(const uint8_t* rgb) {
  if (rmt_tx_wait_all_done(channel_, kTransmitTimeoutMs) != ESP_OK) return false;
  rmt_symbol_word_t reset{};
  reset.duration0 = kResetTicks;
  reset.duration1 = 1;
  size_t next = 0;
  symbols_[next++] = reset;
  for (size_t pixel = 0; pixel < count_; ++pixel) {
    for (size_t component : kGrbOrder) {
      const uint8_t color = rgb ? (rgb[pixel * 3 + component] * brightness_ + 127) / 255 : 0;
      for (int bit = 7; bit >= 0; --bit) {
        auto& symbol = symbols_[next++];
        symbol.level0 = 1;
        symbol.level1 = 0;
        symbol.duration0 = color & (1 << bit) ? 17 : 7;
        symbol.duration1 = kBitTicks - symbol.duration0;
      }
    }
  }
  symbols_[next++] = reset;

  rmt_transmit_config_t config{};
  config.flags.queue_nonblocking = true;
  return rmt_transmit(channel_, encoder_, symbols_.data(), next * sizeof(symbols_[0]), &config) == ESP_OK &&
         rmt_tx_wait_all_done(channel_, kTransmitTimeoutMs) == ESP_OK;
}

bool BoardWs2812::end() {
  if (enabled_) {
    if (!send(nullptr) || rmt_disable(channel_) != ESP_OK) return false;
    enabled_ = false;
  }
  if (channel_) {
    if (rmt_del_channel(channel_) != ESP_OK) return false;
    channel_ = nullptr;
  }
  if (encoder_) {
    if (rmt_del_encoder(encoder_) != ESP_OK) return false;
    encoder_ = nullptr;
  }
  return true;
}

}  // namespace ai_maker
