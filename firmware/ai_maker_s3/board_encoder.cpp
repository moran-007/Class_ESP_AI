#include "board_encoder.h"

#include <driver/gpio.h>

namespace ai_maker {
namespace {
constexpr int kLowLimit = -30000;
constexpr int kHighLimit = 30000;
constexpr int kMaxFilterNs = 10000;
}  // namespace

bool BoardEncoder::begin(int a, int b, int filter_ns) {
  if (unit_ || a == b || !GPIO_IS_VALID_GPIO(a) || !GPIO_IS_VALID_GPIO(b) ||
      filter_ns < 0 || filter_ns > kMaxFilterNs) return false;

  gpio_config_t inputs{};
  inputs.pin_bit_mask = (1ULL << a) | (1ULL << b);
  inputs.mode = GPIO_MODE_INPUT;
  inputs.pull_up_en = GPIO_PULLUP_DISABLE;
  inputs.pull_down_en = GPIO_PULLDOWN_DISABLE;
  inputs.intr_type = GPIO_INTR_DISABLE;
  if (gpio_config(&inputs) != ESP_OK) return false;

  pcnt_unit_config_t unit_config{};
  unit_config.low_limit = kLowLimit;
  unit_config.high_limit = kHighLimit;
  unit_config.flags.accum_count = true;
  if (pcnt_new_unit(&unit_config, &unit_) != ESP_OK) return false;

  const pcnt_glitch_filter_config_t filter{static_cast<uint32_t>(filter_ns)};
  pcnt_chan_config_t channel_a_config{};
  channel_a_config.edge_gpio_num = a;
  channel_a_config.level_gpio_num = b;
  pcnt_chan_config_t channel_b_config{};
  channel_b_config.edge_gpio_num = b;
  channel_b_config.level_gpio_num = a;

  // Both edges of A and B count. A leading B gives a positive count.
  // IDF enables pull-ups when it creates a channel. Restore passive inputs.
  if ((filter_ns > 0 && pcnt_unit_set_glitch_filter(unit_, &filter) != ESP_OK) ||
      pcnt_new_channel(unit_, &channel_a_config, &channel_a_) != ESP_OK ||
      pcnt_new_channel(unit_, &channel_b_config, &channel_b_) != ESP_OK ||
      gpio_set_pull_mode(static_cast<gpio_num_t>(a), GPIO_FLOATING) != ESP_OK ||
      gpio_set_pull_mode(static_cast<gpio_num_t>(b), GPIO_FLOATING) != ESP_OK ||
      pcnt_channel_set_edge_action(channel_a_, PCNT_CHANNEL_EDGE_ACTION_DECREASE, PCNT_CHANNEL_EDGE_ACTION_INCREASE) != ESP_OK ||
      pcnt_channel_set_edge_action(channel_b_, PCNT_CHANNEL_EDGE_ACTION_INCREASE, PCNT_CHANNEL_EDGE_ACTION_DECREASE) != ESP_OK ||
      pcnt_channel_set_level_action(channel_a_, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE) != ESP_OK ||
      pcnt_channel_set_level_action(channel_b_, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE) != ESP_OK ||
      pcnt_unit_add_watch_point(unit_, kLowLimit) != ESP_OK ||
      pcnt_unit_add_watch_point(unit_, kHighLimit) != ESP_OK ||
      pcnt_unit_enable(unit_) != ESP_OK) {
    end();
    return false;
  }
  enabled_ = true;
  if (pcnt_unit_clear_count(unit_) != ESP_OK || pcnt_unit_start(unit_) != ESP_OK) {
    end();
    return false;
  }
  running_ = true;
  return true;
}

bool BoardEncoder::read(int& count) { return running_ && pcnt_unit_get_count(unit_, &count) == ESP_OK; }

bool BoardEncoder::clear() { return running_ && pcnt_unit_clear_count(unit_) == ESP_OK; }

bool BoardEncoder::end() {
  if (!unit_) return true;
  if (running_) {
    if (pcnt_unit_stop(unit_) != ESP_OK) return false;
    running_ = false;
  }
  if (enabled_) {
    if (pcnt_unit_disable(unit_) != ESP_OK) return false;
    enabled_ = false;
  }
  if (channel_b_) {
    if (pcnt_del_channel(channel_b_) != ESP_OK) return false;
    channel_b_ = nullptr;
  }
  if (channel_a_) {
    if (pcnt_del_channel(channel_a_) != ESP_OK) return false;
    channel_a_ = nullptr;
  }
  if (pcnt_del_unit(unit_) != ESP_OK) return false;
  unit_ = nullptr;
  return true;
}

}  // namespace ai_maker
