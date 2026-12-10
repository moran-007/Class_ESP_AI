#include "device_core.h"
#include <limits>

namespace ai_maker {
namespace {
std::string clockText(const ClockSnapshot& snapshot, const std::string& format) {
  const bool valid = snapshot.valid && snapshot.source == "ntp" && snapshot.local.size() == 19;
  const std::string date = valid ? snapshot.local.substr(0, 10) : "---- -- --";
  const std::string time = valid ? snapshot.local.substr(11, 8) : "--:--:--";
  return format == "date" ? date : format == "time" ? time : date + "\n" + time;
}
}

DeviceCore::ProgramVariable* DeviceCore::findProgramVariable(const std::string& name) {
  for (auto& variable : program_variables_) if (variable.name == name) return &variable;
  return nullptr;
}

void DeviceCore::clearProgramPage(bool clear_text_overrides) {
  program_page_.clear(); program_page_changed_ = false; program_visible_values_.clear();
  program_visible_clocks_.clear();
  if (clear_text_overrides) program_page_text_overrides_.clear();
}

bool DeviceCore::tickProgramVariables(uint32_t now_ms) {
  // Compute first, commit second: a failing variable cannot leave a half-tick
  // snapshot visible to another binding. No runtime value is written to NVS.
  std::array<int64_t, 8> values{};
  std::array<uint32_t, 8> clocks{};
  for (size_t index = 0; index < program_variables_.size(); ++index) {
    const auto& variable = program_variables_[index];
    values[index] = variable.value; clocks[index] = variable.last_ms;
    if (!variable.interval_ms || !variable.step) continue;
    const uint32_t ticks = static_cast<uint32_t>(now_ms - variable.last_ms) / variable.interval_ms;
    if (!ticks) continue;
    // Validated interval >=50ms and signed32 step keep this product in int64.
    const int64_t delta = static_cast<int64_t>(ticks) * variable.step;
    if ((delta > 0 && variable.value > std::numeric_limits<int64_t>::max() - delta) ||
        (delta < 0 && variable.value < std::numeric_limits<int64_t>::min() - delta)) {
      failProgram("Program variable reached its signed64bit limit"); return false;
    }
    values[index] += delta;
    clocks[index] += ticks * variable.interval_ms;
  }
  for (size_t index = 0; index < program_variables_.size(); ++index) {
    program_variables_[index].value = values[index]; program_variables_[index].last_ms = clocks[index];
  }
  return true;
}

bool DeviceCore::renderProgramPage() {
  if (program_page_.empty()) return true;
  const ProgramPage* page = nullptr;
  for (const auto& candidate : program_.pages) if (candidate.id == program_page_) page = &candidate;
  if (!page || !display_.enabled) return false;
  if (!display_active_ || !display_driver_ok_) {
    if ((display_active_ || !display_driver_ok_) && !hardware_.releaseDisplay()) {
      display_driver_ok_ = false; return false;
    }
    display_active_ = false;
    display_driver_ok_ = hardware_.beginDisplay(display_);
    if (!display_driver_ok_) { hardware_.releaseDisplay(); return false; }
    display_active_ = true; display_brightness_ = display_.brightness;
    program_page_changed_ = true;
  }
  const bool full = program_page_changed_;
  ClockSnapshot clock;
  if (!program_visible_clocks_.empty()) clock = hardware_.clockStatus();
  if (!full) {
    bool changed = false;
    for (const auto& previous : program_visible_values_) {
      const auto* variable = findProgramVariable(previous.first);
      if (!variable || variable->value != previous.second) { changed = true; break; }
    }
    for (const auto& previous : program_visible_clocks_)
      if (clockText(clock, previous.second.format) != previous.second.text) { changed = true; break; }
    // Most loop ticks do not change a visible value. Avoid JSON parsing and
    // allocation on those ticks, including when only hidden values advance.
    if (!changed) return true;
  }
  if (full) {
    program_visible_clocks_.clear();
    // A page always owns a complete frame. Its dynamic fields are drawn last
    // so their clearing rectangles have identical semantics on later updates.
    if (page->instructions.empty() || page->instructions.front().op != "display.fill")
      if (!hardware_.fillDisplay(0)) { display_driver_ok_ = false; return false; }
    for (size_t index = 0; index < page->instructions.size(); ++index) {
      const auto& instruction = page->instructions[index];
      if (instruction.op == "display.value" || instruction.op == "display.clock") continue;
      JsonDocument args;
      if (deserializeJson(args, instruction.args_json)) return false;
      bool ok = false;
      if (instruction.op == "display.fill") ok = hardware_.fillDisplay(args["color"]);
      else if (instruction.op == "display.text") {
        std::string value = args["text"].as<std::string>();
        const auto overrides = program_page_text_overrides_.find(program_page_);
        if (overrides != program_page_text_overrides_.end()) {
          const auto replacement = overrides->second.find(index);
          if (replacement != overrides->second.end()) value = replacement->second;
        }
        ok = hardware_.textDisplay(args["x"], args["y"], value, args["color"]);
      }
      else if (instruction.op == "display.rect")
        ok = hardware_.rectDisplay(args["x"], args["y"], args["width"], args["height"], args["color"], args["filled"]);
      else if (instruction.op == "display.line")
        ok = hardware_.lineDisplay(args["x0"], args["y0"], args["x1"], args["y1"], args["color"]);
      if (!ok) { display_driver_ok_ = false; return false; }
    }
    shown_page_.clear(); page_text_overrides_.clear(); standalone_active_ = false;
  }
  std::map<std::string, int64_t> visible;
  bool clock_read = !full && !program_visible_clocks_.empty();
  for (size_t index = 0; index < page->instructions.size(); ++index) {
    const auto& instruction = page->instructions[index];
    if (instruction.op != "display.value" && instruction.op != "display.clock") continue;
    JsonDocument args;
    if (deserializeJson(args, instruction.args_json)) return false;
    if (instruction.op == "display.clock") {
      if (!clock_read) { clock = hardware_.clockStatus(); clock_read = true; }
      const std::string format = args["format"].as<std::string>();
      const std::string value = clockText(clock, format);
      const auto previous = program_visible_clocks_.find(index);
      if (!full && previous != program_visible_clocks_.end() && previous->second.text == value) continue;
      display_driver_ok_ = hardware_.rectDisplay(args["x"], args["y"], args["width"], args["height"], args["background"], true) &&
          hardware_.textDisplay(args["x"], args["y"], value, args["color"]);
      if (!display_driver_ok_) return false;
      program_visible_clocks_[index] = {format, value};
      continue;
    }
    const std::string name = args["name"].as<std::string>();
    const auto* variable = findProgramVariable(name);
    if (!variable) return false;
    visible[name] = variable->value;
    const auto previous = program_visible_values_.find(name);
    if (!full && previous != program_visible_values_.end() && previous->second == variable->value) continue;
    std::string text = std::to_string(variable->value);
    const size_t capacity = args["width"].as<size_t>() / 7;
    if (text.size() > capacity) text.assign(capacity, '#');
    display_driver_ok_ = hardware_.rectDisplay(args["x"], args["y"], args["width"], args["height"], args["background"], true) &&
        hardware_.textDisplay(args["x"], args["y"], text, args["color"]);
    if (!display_driver_ok_) return false;
  }
  program_visible_values_ = std::move(visible); program_page_changed_ = false;
  return true;
}

}  // namespace ai_maker
