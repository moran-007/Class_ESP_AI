#include "device_core.h"
#include <cstring>
#include <initializer_list>
#include <limits>

namespace ai_maker {
namespace {
void rejectProgram(JsonDocument& r, const char* code, const std::string& error) {
  r["ok"] = false; r["code"] = code; r["message"] = error; r.remove("data");
}
bool fields(JsonObjectConst object, std::initializer_list<const char*> names) {
  for (JsonPairConst p : object) {
    bool found = false;
    for (const char* name : names) if (p.key() == name) found = true;
    if (!found) return false;
  }
  return true;
}
std::string jsonProgram(JsonVariantConst v) { std::string s; serializeJson(v, s); return s; }
bool completeRecord(const std::string& source) {
  const auto blank = [](char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; };
  size_t start = 0;
  while (start < source.size() && blank(source[start])) ++start;
  if (start == source.size() || source[start] != '{') return false;
  int depth = 0; bool quoted = false, escaped = false;
  for (size_t i = start; i < source.size(); ++i) {
    const char c = source[i];
    if (!c) return false;
    if (quoted) {
      if (escaped) escaped = false;
      else if (c == '\\') escaped = true;
      else if (c == '"') quoted = false;
    } else if (c == '"') quoted = true;
    else if (c == '{' || c == '[') ++depth;
    else if (c == '}' || c == ']') {
      if (--depth < 0) return false;
      if (!depth) {
        for (++i; i < source.size(); ++i) if (!blank(source[i])) return false;
        return true;
      }
    }
  }
  return false;
}
}

bool DeviceCore::validateProgram(const std::string& source, ProgramModel& out, std::string& error) const {
  ProgramModel candidate;
  std::bitset<49> reserved;
  if (kUnifiedBoard)
    for (size_t pin = 0; pin < reserved.size(); ++pin) reserved.set(pin, pinReserved(static_cast<int>(pin)));
  if (!parseProgram(source, candidate, error, reserved)) return false;
  if (!candidate.test_kind.empty() && !kUnifiedBoard) {
    error = "Standalone diagnostics need the unified firmware"; return false;
  }
  JsonDocument config;
  if (deserializeJson(config, candidate.config_json)) { error = "Invalid program configuration"; return false; }
  std::array<ServoSpec, kMaxServos> servos{}; size_t count = 0; DisplaySpec display;
  if (!parseConfig(config.as<JsonObjectConst>(), servos, count, display, error, true)) return false;
  out = std::move(candidate); return true;
}

std::string DeviceCore::programState(const ProgramModel& model, bool enabled, bool loop) const {
  JsonDocument record, body;
  record["storage_version"] = 1; record["enabled"] = enabled; record["loop"] = loop;
  if (model.canonical.empty()) record["program"] = nullptr;
  else {
    deserializeJson(body, model.canonical, DeserializationOption::NestingLimit(24));
    record["program"].set(body.as<JsonVariantConst>());
  }
  return jsonProgram(record.as<JsonVariantConst>());
}

void DeviceCore::loadProgram() {
  const std::string saved = hardware_.loadProgramState();
  if (saved.empty()) return;
  JsonDocument record;
  if (saved.size() > 3584 || !completeRecord(saved) || deserializeJson(record, saved, DeserializationOption::NestingLimit(24)) ||
      !record.is<JsonObjectConst>() || !fields(record.as<JsonObjectConst>(), {"storage_version", "enabled", "loop", "program"}) ||
      !record["storage_version"].is<int>() || record["storage_version"].is<bool>() || record["storage_version"] != 1 ||
      !record["enabled"].is<bool>() || !record["loop"].is<bool>() || record.as<JsonObjectConst>().size() != 4) {
    program_error_ = "Invalid saved program record; clear or save it again"; return;
  }
  if (record["program"].isNull()) {
    if (record["enabled"].as<bool>() || record["loop"].as<bool>()) program_error_ = "Invalid empty program policy";
    return;
  }
  if (!validateProgram(jsonProgram(record["program"]), program_, program_error_)) return;
  if (program_.has_counter && record["loop"].as<bool>()) {
    program_ = ProgramModel{}; program_error_ = "Counter programs cannot use root loop"; return;
  }
  if (!program_.test_kind.empty() && record["loop"].as<bool>()) {
    program_ = ProgramModel{}; program_error_ = "Diagnostic programs cannot use root loop"; return;
  }
  program_enabled_ = record["enabled"]; program_loop_ = record["loop"];
  program_boot_pending_ = program_enabled_ && !maintenance_ && !storage_fault_;
}

void DeviceCore::writeProgramInfo(JsonObject target) const {
  target["saved"] = !program_.canonical.empty(); target["enabled"] = program_enabled_;
  target["loop"] = program_loop_; target["running"] = program_running_;
  target["boot_pending"] = program_boot_pending_; target["instruction"] = program_pc_;
  target["error"] = program_error_; target["cleanup_required"] = program_context_active_ && !program_running_;
  target["physical_verified"] = false;
  target["schema_version"] = program_.schema_version;
  target["interactive"] = program_interactive_;
  target["page"] = program_page_;
  if (kUnifiedBoard) writeProgramTestInfo(target["test"].to<JsonObject>());
  auto variables = target["variables"].to<JsonObject>();
  for (const auto& variable : program_variables_) variables[variable.name] = variable.value;
  auto counter = target["counter"].to<JsonObject>();
  counter["active"] = program_counter_.active; counter["name"] = program_counter_.name;
  counter["value"] = program_counter_.value; counter["interval_ms"] = program_counter_.interval_ms;
}

void DeviceCore::restoreProgramConfiguration() {
  if (!program_context_active_) return;
  servos_ = program_previous_servos_; servo_count_ = program_previous_servo_count_;
  display_ = program_previous_display_; display_brightness_ = display_.brightness;
  audio_ = program_previous_audio_;  // Restore mapping; never auto-start recording/playback.
  program_context_active_ = false;
}

bool DeviceCore::startProgram(uint32_t now_ms, bool interactive) {
  if (program_.canonical.empty() || maintenance_ || storage_fault_) return false;
  if (programIndicatorConflict(program_)) {
    program_error_ = "RESOURCE_CONFLICT: Saved program uses the wireless indicator output"; return false;
  }
  if (interactive && (program_.schema_version != 2 || session_.empty() || !program_.test_kind.empty())) {
    program_error_ = "Interactive mode requires schema2 without a diagnostic and an owning USB session"; return false;
  }
  if (!stopOutputs()) { program_error_ = "Output cleanup failed before program start"; return false; }
  JsonDocument config;
  deserializeJson(config, program_.config_json);
  std::array<ServoSpec, kMaxServos> next{}; size_t count = 0; DisplaySpec display; std::string error;
  if (!parseConfig(config.as<JsonObjectConst>(), next, count, display, error, !interactive)) {
    program_error_ = error; return false;
  }
  program_previous_servos_ = servos_; program_previous_servo_count_ = servo_count_;
  program_previous_display_ = display_;
  program_previous_audio_ = audio_;
  if (!interactive) clearAudioSession();
  servos_ = next; servo_count_ = count; display_ = display; display_brightness_ = display_.brightness;
  program_context_active_ = program_running_ = true;
  program_interactive_ = interactive;
  program_counter_ = ProgramCounter{};
  program_test_ = ProgramTestResult{};
  program_variables_.clear();
  for (const auto& spec : program_.variables)
    program_variables_.push_back({spec.name, spec.start, spec.step, spec.interval_ms, now_ms});
  program_pc_ = 0; program_waiting_ = false; program_error_.clear();
  if (interactive && audio_.enabled) {
    // The old audio driver was released by stopOutputs(). Reuse the public
    // initialization and failure/ownership path, without starting capture.
    JsonDocument empty, response;
    response["ok"] = true; response["data"].to<JsonObject>();
    dispatchAudio("audio.begin", empty.to<JsonObject>(), response);
    if (!response["ok"].as<bool>()) {
      failProgram("Interactive audio initialization failed: " + response["message"].as<std::string>()); return false;
    }
  }
  return true;
}

void DeviceCore::failProgram(const std::string& error) {
  program_error_ = error;
  if (!stopOutputs()) program_error_ += "; output cleanup failed";
}

bool DeviceCore::renderProgramCounter() {
  if (!display_active_ || !display_driver_ok_) return false;
  const auto& c = program_counter_;
  display_driver_ok_ = hardware_.rectDisplay(c.x, c.y, c.width, c.height, c.background, true) &&
      hardware_.textDisplay(c.x, c.y, std::to_string(c.value), c.color);
  return display_driver_ok_;
}

void DeviceCore::tickProgramCounter(uint32_t now_ms) {
  auto& c = program_counter_;
  const uint32_t elapsed = static_cast<uint32_t>(now_ms - c.last_ms);
  const uint32_t ticks = elapsed / c.interval_ms;
  if (!ticks) return;
  const uint64_t room = static_cast<uint64_t>(std::numeric_limits<int64_t>::max() - c.value);
  if (static_cast<uint64_t>(ticks) > room / c.step) { failProgram("Counter reached its signed64bit limit"); return; }
  c.value += static_cast<int64_t>(ticks) * c.step;
  c.last_ms += ticks * c.interval_ms;
  if (!renderProgramCounter()) failProgram("Counter display update failed");
}

void DeviceCore::tickProgram(uint32_t now_ms) {
  if (program_boot_pending_) {
    program_boot_pending_ = false;
    if (!startProgram(now_ms)) return;
  }
  if (!program_running_) return;
  if (maintenance_ || storage_fault_) { failProgram("Program interrupted by maintenance or storage fault"); return; }
  if (program_.schema_version == 2 && !tickProgramVariables(now_ms)) return;
  if (program_test_.state == ProgramTestResult::State::Running) { tickProgramTest(now_ms); return; }
  if (program_counter_.active) { tickProgramCounter(now_ms); return; }
  if (program_waiting_) {
    if (static_cast<uint32_t>(now_ms - program_wait_since_) < program_wait_ms_) return;
    program_waiting_ = false;
  }
  // Bound interpreter work independently of loop nesting or incoming USB data.
  // All waits yield; even a tight root loop cannot starve USB or the lease timer.
  for (unsigned budget = 0; budget < 8 && program_running_; ++budget) {
    if (program_pc_ >= program_.instructions.size()) {
      if (program_loop_) { program_pc_ = 0; return; }
      // Page programs keep their background values and visible page alive.
      // Schema1 retains the original finite-flow cleanup behavior.
      if (program_.schema_version == 2) return;
      const bool stopped = stopOutputs();
      if (!stopped) program_error_ = "Program completed; output cleanup failed";
      else if (session_.empty()) resumeDefaultPage();
      return;
    }
    const auto& instruction = program_.instructions[program_pc_++];
    if (instruction.op == "jump") { program_pc_ = instruction.target; continue; }
    JsonDocument args;
    if (deserializeJson(args, instruction.args_json)) { failProgram("Invalid compiled arguments"); return; }
    if (instruction.op.compare(0, 5, "test.") == 0) {
      startProgramTest(instruction.op, args.as<JsonObjectConst>(), now_ms); return;
    }
    if (instruction.op == "pages.show") {
      const std::string id = args["id"].as<std::string>();
      if (program_page_ != id || !display_active_) {
        program_page_ = id; program_page_changed_ = true;
        program_visible_values_.clear();
      }
      continue;
    }
    if (instruction.op == "variable.set" || instruction.op == "variable.add" || instruction.op == "if.variable") {
      auto* variable = findProgramVariable(args["name"].as<std::string>());
      if (!variable) { failProgram("Program variable was not declared"); return; }
      if (instruction.op == "variable.set") variable->value = args["value"].as<int64_t>();
      else if (instruction.op == "variable.add") {
        const int64_t delta = args["delta"].as<int32_t>();
        if ((delta > 0 && variable->value > std::numeric_limits<int64_t>::max() - delta) ||
            (delta < 0 && variable->value < std::numeric_limits<int64_t>::min() - delta)) {
          failProgram("Program variable reached its signed64bit limit"); return;
        }
        variable->value += delta;
      } else {
        const int64_t value = variable->value, threshold = args["value"].as<int64_t>();
        const std::string compare = args["operator"].as<std::string>();
        const bool result = compare == "<" ? value < threshold : compare == "<=" ? value <= threshold :
            compare == "==" ? value == threshold : compare == "!=" ? value != threshold :
            compare == ">=" ? value >= threshold : value > threshold;
        if (!result) program_pc_ = instruction.target;
      }
      continue;
    }
    if (program_.schema_version == 2 && instruction.op == "display.begin" && display_active_ && display_driver_ok_)
      continue;
    if (program_.schema_version == 2 && (instruction.op == "display.fill" || instruction.op == "display.text" ||
        instruction.op == "display.rect" || instruction.op == "display.line" || instruction.op == "display.release"))
      clearProgramPage(false);
    if (instruction.op == "display.counter") {
      // Start its clock on a fresh tick after preceding SPI initialization.
      if (budget) { --program_pc_; return; }
      auto& c = program_counter_;
      c.name = args["name"].as<std::string>(); c.value = args["start"].as<int64_t>();
      c.step = args["step"]; c.interval_ms = args["interval_ms"]; c.last_ms = now_ms;
      c.x = args["x"]; c.y = args["y"]; c.width = args["width"]; c.height = args["height"];
      c.color = args["color"]; c.background = args["background"]; c.active = true;
      if (!renderProgramCounter()) failProgram("Counter display initialization failed");
      return;
    }
    if (instruction.op == "wait") {
      program_wait_since_ = now_ms; program_wait_ms_ = args["ms"]; program_waiting_ = true; return;
    }
    if (instruction.op == "if.digital" || instruction.op == "if.analog") {
      const int pin = args["pin"];
      if (instruction.op == "if.digital") {
        if (modes_[pin] != PinMode::Input && modes_[pin] != PinMode::InputPullup && modes_[pin] != PinMode::InputPulldown) {
          failProgram("Digital condition requires a configured input"); return;
        }
        const int value = hardware_.readDigital(pin);
        if (value != 0 && value != 1) { failProgram("Digital input failed"); return; }
        if (value != args["value"].as<int>()) program_pc_ = instruction.target;
      } else {
        if (modes_[pin] != PinMode::Input) { failProgram("ADC condition requires plain input"); return; }
        const int value = hardware_.readAdc(pin), threshold = args["value"];
        if (value < 0 || value > 4095) { failProgram("ADC input failed"); return; }
        const std::string compare = args["operator"].as<std::string>();
        const bool result = compare == "<" ? value < threshold : compare == "<=" ? value <= threshold :
            compare == "==" ? value == threshold : compare == "!=" ? value != threshold :
            compare == ">=" ? value >= threshold : value > threshold;
        if (!result) program_pc_ = instruction.target;
      }
      continue;
    }
    JsonDocument request, reply;
    request["op"] = instruction.op; request["args"].set(args.as<JsonVariantConst>());
    // Reuse the same driver validation and error paths as live SDK operations.
    // The private marker cannot be selected through a public JSON request.
    const std::string previous_session = session_;
    const uint32_t previous_seen = last_seen_ms_;
    if (session_.empty()) session_ = "program-internal";
    request["session_id"] = session_;
    reply["ok"] = true; internal_program_action_ = true;
    dispatch(request.as<JsonObjectConst>(), reply, now_ms);
    internal_program_action_ = false; session_ = previous_session; last_seen_ms_ = previous_seen;
    if (!reply["ok"].as<bool>()) {
      failProgram(instruction.op + ": " + reply["code"].as<std::string>() + " " + reply["message"].as<std::string>()); return;
    }
  }
}

void DeviceCore::dispatchProgram(const std::string& op, JsonObjectConst args, JsonDocument& response, uint32_t now_ms) {
  auto data = response["data"].as<JsonObject>();
  if (op == "program.page.show" || op == "program.page.text") {
    if (!program_running_ || !program_interactive_ || !program_context_active_ || maintenance_ || storage_fault_)
      return rejectProgram(response, "RESOURCE_CONFLICT", "A healthy interactive schema2 program must own the current session");
    const bool show = op == "program.page.show";
    const auto id = args[show ? "id" : "page_id"].as<JsonString>();
    if (args.size() != (show ? 1U : 3U) || !id.c_str() || id.size() != std::strlen(id.c_str()) ||
        !validPageId(std::string(id.c_str(), id.size())) ||
        !(show ? fields(args, {"id"}) : fields(args, {"page_id", "index", "text"})))
      return rejectProgram(response, "INVALID_ARGUMENT", "Expected a declared Program page and bounded text arguments");
    const ProgramPage* page = nullptr;
    const std::string page_id(id.c_str(), id.size());
    for (const auto& candidate : program_.pages) if (candidate.id == page_id) page = &candidate;
    if (!page) return rejectProgram(response, "INVALID_ARGUMENT", "Program page was not found");
    if (show) {
      if (program_page_ != page_id || !display_active_) {
        clearProgramPage(false); program_page_ = page_id; program_page_changed_ = true;
      }
    } else {
      const auto text = args["text"].as<JsonString>();
      if (!args["index"].is<uint32_t>() || args["index"].is<bool>() ||
          args["index"].as<uint32_t>() >= page->instructions.size() ||
          page->instructions[args["index"].as<size_t>()].op != "display.text" ||
          !text.c_str() || text.size() != std::strlen(text.c_str()) ||
          !validPageText(std::string(text.c_str(), text.size())))
        return rejectProgram(response, "INVALID_ARGUMENT", "Text index must reference a static text instruction and1..192 UTF8 bytes");
      const size_t index = args["index"].as<size_t>();
      const std::string value(text.c_str(), text.size());
      auto& overrides = program_page_text_overrides_[page_id];
      const auto previous = overrides.find(index);
      if (previous == overrides.end() || previous->second != value) {
        overrides[index] = value;
        if (program_page_ == page_id) program_page_changed_ = true;
      }
      data["index"] = index;
    }
    data["id"] = page_id; data["state"] = "commanded"; data["physical_verified"] = false;
    return;
  }
  if (op == "program.download") {
    if (!fields(args, {})) return rejectProgram(response, "INVALID_ARGUMENT", "download takes no arguments");
    if (program_.canonical.empty()) return rejectProgram(response, "DEVICE_NOT_FOUND", "No saved program");
    JsonDocument body; deserializeJson(body, program_.canonical, DeserializationOption::NestingLimit(24));
    data["program"].set(body.as<JsonVariantConst>()); data["enabled"] = program_enabled_; data["loop"] = program_loop_; return;
  }
  if (op == "program.stop") {
    if (!fields(args, {})) return rejectProgram(response, "INVALID_ARGUMENT", "stop takes no arguments");
    program_boot_pending_ = false;
    if (program_context_active_ && !stopOutputs()) return rejectProgram(response, "HARDWARE_ERROR", "Program cleanup failed");
    data["stopped"] = true; return;
  }
  if (op == "program.start") {
    const bool has_interactive = !args["interactive"].isUnbound();
    if (!fields(args, {"interactive"}) || (has_interactive && !args["interactive"].is<bool>()))
      return rejectProgram(response, "INVALID_ARGUMENT", "start optionally accepts one boolean interactive argument");
    const bool interactive = has_interactive && args["interactive"].as<bool>();
    if (maintenance_ || storage_fault_) return rejectProgram(response, "MAINTENANCE_REQUIRED", "Leave maintenance with valid storage before starting");
    if (program_.canonical.empty()) return rejectProgram(response, "DEVICE_NOT_FOUND", "No saved program");
    if (interactive && (program_.schema_version != 2 || !program_.test_kind.empty()))
      return rejectProgram(response, "PROGRAM_INVALID", "Interactive mode requires schema2 without a diagnostic");
    if (programIndicatorConflict(program_))
      return rejectProgram(response, "RESOURCE_CONFLICT", "Saved program uses the wireless indicator output; disable the indicator before starting");
    if (!startProgram(now_ms, interactive)) return rejectProgram(response, "HARDWARE_ERROR", program_error_);
    writeProgramInfo(data); return;
  }
  if (op != "program.save" && op != "program.enable" && op != "program.disable" && op != "program.clear")
    return rejectProgram(response, "UNSUPPORTED_OPERATION", "Unknown program operation");
  if (!maintenance_) return rejectProgram(response, "MAINTENANCE_REQUIRED", "Enter maintenance before changing a saved program");
  ProgramModel next = program_; bool enabled = program_enabled_, loop = program_loop_;
  if (op == "program.save") {
    if (!fields(args, {"program", "loop", "autostart"}) || !args["program"].is<JsonObjectConst>() ||
        !args["loop"].is<bool>() || !args["autostart"].is<bool>())
      return rejectProgram(response, "INVALID_ARGUMENT", "save requires program, boolean loop and autostart");
    std::string error;
    if (!validateProgram(jsonProgram(args["program"]), next, error))
      return rejectProgram(response, error.compare(0, 17, "RESOURCE_CONFLICT") == 0 ? "RESOURCE_CONFLICT" : "PROGRAM_INVALID", error);
    if (programIndicatorConflict(next)) return rejectProgram(response, "RESOURCE_CONFLICT", "Program uses the wireless indicator output");
    enabled = args["autostart"]; loop = args["loop"];
    if (next.has_counter && loop) return rejectProgram(response, "PROGRAM_INVALID", "Counter runs continuously; use loop=false");
    if (!next.test_kind.empty() && loop)
      return rejectProgram(response, "PROGRAM_INVALID", "Standalone diagnostics require loop=false");
  } else {
    if (!fields(args, {})) return rejectProgram(response, "INVALID_ARGUMENT", "Unknown program arguments");
    if (op == "program.enable" && next.canonical.empty()) return rejectProgram(response, "DEVICE_NOT_FOUND", "No saved program");
    if (op == "program.clear") { next = ProgramModel{}; loop = false; }
    enabled = op == "program.enable";
  }
  if (!stopOutputs()) return rejectProgram(response, "HARDWARE_ERROR", "Release outputs before saving a program");
  const std::string saved = programState(next, enabled, loop);
  if (saved.size() > 3584 || !hardware_.saveProgramState(saved))
    return rejectProgram(response, "STORAGE_ERROR", "Program was not confirmed saved; previous in-memory program retained, no automatic retry");
  program_ = std::move(next); program_enabled_ = enabled; program_loop_ = loop;
  program_variables_.clear();
  if (op == "program.save" || op == "program.clear") program_test_ = ProgramTestResult{};
  if (op == "program.clear") program_counter_ = ProgramCounter{};
  program_pc_ = 0; program_error_.clear(); writeProgramInfo(data);
}
}  // namespace ai_maker
