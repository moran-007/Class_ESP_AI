#include "program_model.h"
#include "device_core.h"
#include <cstring>
#include <initializer_list>
#include <cstdint>
#include <limits>
#include <utility>

namespace ai_maker {
namespace {
bool number(JsonVariantConst value, int low, int high) {
  return value.is<int>() && !value.is<bool>() && value.as<int>() >= low && value.as<int>() <= high;
}
bool signed64(JsonVariantConst value) { return value.is<int64_t>() && !value.is<bool>(); }
bool signed32(JsonVariantConst value) {
  return signed64(value) && value.as<int64_t>() >= std::numeric_limits<int32_t>::min() &&
      value.as<int64_t>() <= std::numeric_limits<int32_t>::max();
}
bool comparison(JsonVariantConst value) {
  return value == "<" || value == "<=" || value == "==" || value == "!=" || value == ">=" || value == ">";
}
bool keys(JsonObjectConst object, std::initializer_list<const char*> allowed) {
  for (JsonPairConst pair : object) {
    bool found = false;
    for (const auto* name : allowed) if (pair.key() == name) found = true;
    if (!found) return false;
  }
  return true;
}
bool string(JsonVariantConst value, size_t limit) {
  if (!value.is<const char*>()) return false;
  const auto s = value.as<JsonString>();
  return s.size() > 0 && s.size() <= limit && std::strlen(s.c_str()) == s.size();
}
bool name(JsonVariantConst value) {
  if (!string(value, 24)) return false;
  const auto letter = [](char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); };
  const auto text = value.as<std::string>();
  if (!letter(text[0])) return false;
  for (char c : text) if (!letter(c) && !(c >= '0' && c <= '9') && c != '_') return false;
  return true;
}
bool utf8(JsonVariantConst input) {
  if (!string(input, 192)) return false;
  const auto text = input.as<std::string>();
  for (size_t i = 0; i < text.size();) {
    const auto lead = static_cast<uint8_t>(text[i++]);
    uint32_t cp = lead; int extra = 0;
    if (lead >= 0xc2 && lead <= 0xdf) { cp = lead & 31; extra = 1; }
    else if (lead >= 0xe0 && lead <= 0xef) { cp = lead & 15; extra = 2; }
    else if (lead >= 0xf0 && lead <= 0xf4) { cp = lead & 7; extra = 3; }
    else if (lead >= 0x80) return false;
    if (i + static_cast<size_t>(extra) > text.size()) return false;
    for (int j = 0; j < extra; ++j) {
      const auto tail = static_cast<uint8_t>(text[i++]);
      if ((tail & 0xc0) != 0x80) return false;
      cp = (cp << 6) | (tail & 63);
    }
    if ((extra == 1 && cp < 0x80) || (extra == 2 && cp < 0x800) || (extra == 3 && cp < 0x10000) ||
        cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff) ||
        (cp < 32 && cp != 10) || (cp >= 0x7f && cp <= 0x9f)) return false;
  }
  return true;
}
bool oneObject(const std::string& text) {
  const auto whitespace = [](char c) { return c == ' ' || c == '\r' || c == '\n' || c == '\t'; };
  size_t start = 0;
  while (start < text.size() && whitespace(text[start])) ++start;
  if (start == text.size() || text[start] != '{') return false;
  int depth = 0; bool quoted = false, escape = false;
  for (size_t i = start; i < text.size(); ++i) {
    const char c = text[i];
    if (quoted) {
      if (escape) escape = false;
      else if (c == '\\') escape = true;
      else if (c == '"') quoted = false;
    } else if (c == '"') quoted = true;
    else if (c == '{' || c == '[') ++depth;
    else if (c == '}' || c == ']') {
      if (--depth < 0) return false;
      if (depth == 0) {
        for (++i; i < text.size(); ++i) if (!whitespace(text[i])) return false;
        return true;
      }
    }
  }
  return false;
}
std::string json(JsonVariantConst value) { std::string result; serializeJson(value, result); return result; }

struct Compiler {
  JsonObjectConst config;
  ProgramModel& model;
  std::string& error;
  const std::bitset<49>& reserved;
  size_t nodes = 0;

  bool fail(const char* message) { error = message; return false; }
  bool variable(JsonVariantConst value) const {
    if (!name(value)) return false;
    const auto id = value.as<std::string>();
    for (const auto& item : model.variables) if (item.name == id) return true;
    return false;
  }
  bool page(JsonVariantConst value) const {
    if (!name(value)) return false;
    const auto id = value.as<std::string>();
    for (const auto& item : model.pages) if (item.id == id) return true;
    return false;
  }
  bool mappedPin(int pin) const {
    for (JsonVariantConst servo : config["servos"].as<JsonArrayConst>())
      if (number(servo["pin"], 0, 48) && servo["pin"].as<int>() == pin) return true;
    const auto display = config["display"].as<JsonObjectConst>();
    for (const auto* field : {"sck", "mosi", "cs", "dc", "rst", "backlight"})
      if (number(display[field], 0, 48) && display[field].as<int>() == pin) return true;
    return false;
  }
  bool pin(JsonVariantConst value, bool adc = false) const {
    if (!number(value, 0, 48)) return false;
    const int p = value.as<int>();
    return DeviceCore::validPin(p) && !DeviceCore::reservedPin(p) && !reserved.test(p) &&
        !mappedPin(p) && (!adc || DeviceCore::adcPin(p));
  }
  JsonObjectConst servo(JsonVariantConst device) const {
    if (!name(device)) return {};
    for (JsonVariantConst item : config["servos"].as<JsonArrayConst>())
      if (item["name"] == device) return item.as<JsonObjectConst>();
    return {};
  }
  bool displaySize(int& width, int& height) const {
    const auto d = config["display"].as<JsonObjectConst>();
    if (!number(d["rotation"], 0, 3)) return false;
    if (d["panel"] == "st7735s_128x160") { width = 128; height = 160; }
    else if (d["panel"] == "st7789_240x320") { width = 240; height = 320; }
    else if (d["panel"] == "st7789_240x240") width = height = 240;
    else return false;
    if (d["rotation"].as<int>() % 2) std::swap(width, height);
    return true;
  }
  bool testPins(JsonObjectConst args, std::initializer_list<const char*> names, size_t required) const {
    std::bitset<49> used;
    for (const auto* name : names) {
      const bool optional = required == 0;
      if (!optional) --required;
      if (optional && number(args[name], -1, -1)) continue;
      if (!pin(args[name])) return false;
      const int gpio = args[name].as<int>();
      if (used.test(gpio)) return false;
      used.set(gpio);
    }
    return true;
  }
  bool testAction(const std::string& op, JsonObjectConst args) const {
    if (op == "test.audio") {
      const auto mode = args["mode"];
      if (args.size() != 11 ||
          !keys(args, {"mode", "bclk", "ws", "din", "dout", "sd", "mic_channel", "volume", "frequency", "duration_ms", "min_peak"}) ||
          !testPins(args, {"bclk", "ws", "din", "dout", "sd"}, 2) ||
          (args["mic_channel"] != "left" && args["mic_channel"] != "right") ||
          !number(args["volume"], 0, 100) || !number(args["frequency"], 80, 4000) ||
          !number(args["duration_ms"], 100, 2000) || !number(args["min_peak"], 0, 32767)) return false;
      const bool input = args["din"].as<int>() >= 0, output = args["dout"].as<int>() >= 0;
      return (mode == "tone" && !input && output) ||
          (mode == "record" && input && !output && args["sd"] == -1) ||
          (mode == "echo" && input && output);
    }
    if (op == "test.sd") {
      const auto mode = args["mode"];
      if (mode == "onboard") return args.size() == 1;
      const bool files = mode == "files";
      return (files || mode == "probe") && args.size() == (files ? 10U : 9U) &&
          keys(args, {"mode", "clk", "cmd", "d0", "d1", "d2", "d3", "cd", "frequency_khz", "text"}) &&
          testPins(args, {"clk", "cmd", "d0", "d1", "d2", "d3", "cd"}, 6) &&
          number(args["frequency_khz"], 400, 20000) && (files ?
          string(args["text"], 128) && utf8(args["text"]) : args["text"].isUnbound());
    }
    if (op == "test.camera") {
      const auto format = args["format"];
      int width = 0, height = 0;
      return args.size() == 4 && keys(args, {"format", "show", "min_luma", "sensor_pid"}) &&
          (format == "auto" || format == "jpeg" || format == "rgb565") && args["show"].is<bool>() &&
          number(args["min_luma"], 0, 255) && number(args["sensor_pid"], 0, 65535) &&
          ((!args["show"].as<bool>() && args["min_luma"] == 0) || format == "rgb565") &&
          (!args["show"].as<bool>() || displaySize(width, height));
    }
    return op == "test.network" && args.size() == 2 && keys(args, {"mode", "timeout_ms"}) &&
        (args["mode"] == "wifi" || args["mode"] == "web" || args["mode"] == "clock") &&
        number(args["timeout_ms"], 1000, 30000);
  }
  bool action(const std::string& op, JsonObjectConst args) const {
    if (model.schema_version == 2) {
      if (op == "pages.show") return keys(args, {"id"}) && page(args["id"]);
      if (op == "variable.set") return keys(args, {"name", "value"}) && variable(args["name"]) && signed64(args["value"]);
      if (op == "variable.add") return keys(args, {"name", "delta"}) && variable(args["name"]) && signed32(args["delta"]);
      if (op == "if.variable") return keys(args, {"name", "operator", "value"}) && variable(args["name"]) &&
          comparison(args["operator"]) && signed64(args["value"]);
      if (op == "display.counter") return false;
    }
    if (op == "led.off") return keys(args, {});
    if (op == "led.set") return keys(args, {"red", "green", "blue"}) &&
      number(args["red"], 0, 32) && number(args["green"], 0, 32) && number(args["blue"], 0, 32);
    if (op == "wait") return keys(args, {"ms"}) && number(args["ms"], 1, 60000);
    if (op == "gpio.setup") return keys(args, {"pin", "mode"}) && pin(args["pin"]) &&
      (args["mode"] == "input" || args["mode"] == "input_pullup" || args["mode"] == "input_pulldown" ||
       args["mode"] == "output" || args["mode"] == "pwm");
    if (op == "gpio.write") return keys(args, {"pin", "value"}) && pin(args["pin"]) && number(args["value"], 0, 1);
    if (op == "gpio.release") return keys(args, {"pin"}) && pin(args["pin"]);
    if (op == "pwm.write") return keys(args, {"pin", "duty"}) && pin(args["pin"]) && number(args["duty"], 0, 100);
    if (op == "if.digital") return keys(args, {"pin", "value"}) && pin(args["pin"]) && number(args["value"], 0, 1);
    if (op == "if.analog") return keys(args, {"pin", "operator", "value"}) && pin(args["pin"], true) && number(args["value"], 0, 4095) &&
      comparison(args["operator"]);
    if (op == "servo.move" || op == "servo.release") {
      const auto s = servo(args["device"]);
      if (s.isNull()) return false;
      if (op == "servo.release") return keys(args, {"device"});
      return keys(args, {"device", "angle"}) && number(s["min_angle"], 0, 180) && number(s["max_angle"], 0, 180) &&
        number(args["angle"], s["min_angle"].as<int>(), s["max_angle"].as<int>());
    }
    int width = 0, height = 0;
    if (op.compare(0, 8, "display.") != 0 || !displaySize(width, height)) return false;
    if (op == "display.begin" || op == "display.release") return keys(args, {});
    if (op == "display.brightness") return keys(args, {"percent"}) && number(args["percent"], 0, 100) &&
      number(config["display"]["backlight"], 0, 48);
    if (op == "display.fill") return keys(args, {"color"}) && number(args["color"], 0, 65535);
    if (op == "display.counter") return keys(args, {"name", "start", "step", "interval_ms", "x", "y", "width", "height", "color", "background"}) &&
      name(args["name"]) && args["start"].is<int64_t>() && !args["start"].is<bool>() && args["start"].as<int64_t>() >= 0 &&
      number(args["step"], 1, 2147483647) && number(args["interval_ms"], 50, 60000) &&
      number(args["color"], 0, 65535) && number(args["background"], 0, 65535) &&
      number(args["x"], 0, width - 1) && number(args["y"], 0, height - 1) &&
      number(args["width"], 133, width - args["x"].as<int>()) &&
      number(args["height"], 16, height - args["y"].as<int>());
    if (!number(args["color"], 0, 65535)) return false;
    if (op == "display.text") return keys(args, {"text", "x", "y", "color"}) && utf8(args["text"]) &&
      number(args["x"], 0, width - 1) && number(args["y"], 0, height - 1);
    if (op == "display.rect") return keys(args, {"x", "y", "width", "height", "color", "filled"}) &&
      number(args["x"], 0, width - 1) && number(args["y"], 0, height - 1) &&
      number(args["width"], 1, width - args["x"].as<int>()) && number(args["height"], 1, height - args["y"].as<int>()) &&
      args["filled"].is<bool>();
    if (op == "display.line") return keys(args, {"x0", "y0", "x1", "y1", "color"}) &&
      number(args["x0"], 0, width - 1) && number(args["x1"], 0, width - 1) &&
      number(args["y0"], 0, height - 1) && number(args["y1"], 0, height - 1);
    return false;
  }
  bool variables(JsonArrayConst items) {
    if (items.isNull() || items.size() > 8) return fail("Program supports at most8 integer variables");
    for (JsonVariantConst value : items) {
      const auto item = value.as<JsonObjectConst>();
      if (item.isNull() || !keys(item, {"name", "start", "step", "interval_ms"}) ||
          !name(item["name"]) || variable(item["name"]) || !signed64(item["start"]) || !signed32(item["step"]) ||
          !number(item["interval_ms"], 0, 60000)) return fail("Variable fields, name or integer range are invalid");
      const uint32_t interval = item["interval_ms"].as<uint32_t>();
      if ((interval == 0 && item["step"].as<int32_t>() != 0) || (interval != 0 && interval < 50))
        return fail("Variable interval must be0 with step0, or50 through60000ms");
      model.variables.push_back({item["name"].as<std::string>(), item["start"].as<int64_t>(),
                                item["step"].as<int32_t>(), interval});
    }
    return true;
  }
  bool pages(JsonArrayConst items) {
    if (items.isNull() || items.size() > 8) return fail("Program supports at most8 named pages");
    for (JsonVariantConst value : items) {
      const auto item = value.as<JsonObjectConst>();
      if (item.isNull() || !keys(item, {"id", "steps"}) || !name(item["id"]) || page(item["id"]) ||
          !item["steps"].is<JsonArrayConst>() || item["steps"].size() == 0) return fail("Page requires a unique id and nonempty steps");
      int width = 0, height = 0;
      if (!displaySize(width, height)) return fail("Named pages require a configured screen");
      ProgramPage compiled; compiled.id = item["id"].as<std::string>();
      struct Region { int x, y, width, height; };
      std::vector<Region> regions;
      for (JsonVariantConst step : item["steps"].as<JsonArrayConst>()) {
        if (++nodes > 64) return fail("Program has more than64 steps");
        const auto node = step.as<JsonObjectConst>();
        if (node.isNull() || !keys(node, {"op", "args"}) || !string(node["op"], 32) ||
            !node["args"].is<JsonObjectConst>()) return fail("Page step requires only op and object args");
        const auto op = node["op"].as<std::string>();
        const auto args = node["args"].as<JsonObjectConst>();
        if (op == "display.value" || op == "display.clock") {
          int minimum_width = 7, minimum_height = 16;
          if (op == "display.value") {
            if (!keys(args, {"name", "x", "y", "width", "height", "color", "background"}) ||
                !variable(args["name"])) return fail("Page value field or variable reference is invalid");
          } else {
            if (!keys(args, {"x", "y", "width", "height", "color", "background", "format"}) ||
                !string(args["format"], 8) ||
                (args["format"] != "time" && args["format"] != "date" && args["format"] != "datetime"))
              return fail("Page clock format or fields are invalid");
            minimum_width = args["format"] == "time" ? 56 : 70;
            minimum_height = args["format"] == "datetime" ? 32 : 16;
          }
          if (!number(args["x"], 0, width - 1) || !number(args["y"], 0, height - 1) ||
              !number(args["width"], minimum_width, width - args["x"].as<int>()) ||
              !number(args["height"], minimum_height, height - args["y"].as<int>()) ||
              !number(args["color"], 0, 65535) || !number(args["background"], 0, 65535))
            return fail("Page dynamic field geometry or colors are invalid");
          const Region region{args["x"].as<int>(), args["y"].as<int>(), args["width"].as<int>(), args["height"].as<int>()};
          for (const auto& prior : regions) if (region.x < prior.x + prior.width && prior.x < region.x + region.width &&
              region.y < prior.y + prior.height && prior.y < region.y + region.height) return fail("Page dynamic fields must not overlap");
          regions.push_back(region);
        } else if ((op != "display.fill" && op != "display.text" && op != "display.rect" && op != "display.line") || !action(op, args))
          return fail("Page supports only static drawing, value and clock fields");
        compiled.instructions.push_back({op, json(args), 0});
      }
      model.pages.push_back(std::move(compiled));
    }
    return true;
  }
  bool steps(JsonArrayConst sequence, size_t depth, bool empty_allowed) {
    if (sequence.isNull() || (!empty_allowed && sequence.size() == 0)) return fail("Program branches require step arrays");
    for (size_t position = 0; position < sequence.size(); ++position) {
      const JsonVariantConst value = sequence[position];
      if (++nodes > 64) return fail("Program has more than64 steps");
      const auto node = value.as<JsonObjectConst>();
      if (node.isNull() || !string(node["op"], 32) || !node["args"].is<JsonObjectConst>())
        return fail("Each step requires op and object args");
      const std::string op = node["op"].as<std::string>();
      if (op == "display.counter") {
        if (depth != 0 || position + 1 != sequence.size() || model.has_counter)
          return fail("A counter must be the last root step and cannot appear in a branch");
        model.has_counter = true;
      }
      const bool condition = op == "if.digital" || op == "if.analog" || (model.schema_version == 2 && op == "if.variable");
      const bool test = op.compare(0, 5, "test.") == 0;
      if (test && (depth != 0 || !model.test_kind.empty()))
        return fail("A Program may have one diagnostic in its root steps");
      if (!(condition ? keys(node, {"op", "args", "then", "else"}) : keys(node, {"op", "args"})) ||
          !(test ? testAction(op, node["args"].as<JsonObjectConst>()) :
                   action(op, node["args"].as<JsonObjectConst>()))) return fail("Unsupported or invalid program action arguments");
      if (test) model.test_kind = op.substr(5);
      const size_t index = model.instructions.size();
      model.instructions.push_back({op, json(node["args"]), 0});
      if (condition) {
        if (depth >= 4) return fail("At most4 nested conditions are supported");
        if (!steps(node["then"].as<JsonArrayConst>(), depth + 1, false)) return false;
        const size_t jump = model.instructions.size();
        model.instructions.push_back({"jump", "{}", 0});
        model.instructions[index].target = model.instructions.size();
        bool has_else = false;
        for (JsonPairConst pair : node) if (pair.key() == "else") has_else = true;
        if (has_else && !steps(node["else"].as<JsonArrayConst>(), depth + 1, true)) return false;
        model.instructions[jump].target = model.instructions.size();
      }
      if (model.instructions.size() > 128) return fail("Compiled program exceeds128 instructions");
    }
    return true;
  }
};
}  // namespace

bool parseProgram(const std::string& source, ProgramModel& output, std::string& error,
                  const std::bitset<49>& reserved) {
  error.clear();
  if (source.empty() || source.size() > kMaxProgramBytes || source.find('\0') != std::string::npos || !oneObject(source)) {
    error = "Program must be a single bounded JSON object"; return false;
  }
  JsonDocument doc;
  if (deserializeJson(doc, source, DeserializationOption::NestingLimit(24)) || !doc.is<JsonObjectConst>()) {
    error = "Program JSON cannot be parsed"; return false;
  }
  const auto root = doc.as<JsonObjectConst>();
  if (!number(root["schema_version"], 1, 2) ||
      !root["config"].is<JsonObjectConst>() || !root["steps"].is<JsonArrayConst>()) {
    error = "Expected schema_version1 or2, config object and steps array"; return false;
  }
  const int version = root["schema_version"].as<int>();
  if ((version == 1 && !keys(root, {"schema_version", "config", "steps"})) ||
      (version == 2 && (!keys(root, {"schema_version", "config", "variables", "pages", "steps"}) ||
                       !root["variables"].is<JsonArrayConst>() || !root["pages"].is<JsonArrayConst>()))) {
    error = "Program root fields do not match its schema version"; return false;
  }
  ProgramModel candidate;
  candidate.schema_version = version;
  candidate.canonical = json(root); candidate.config_json = json(root["config"]);
  Compiler compiler{root["config"].as<JsonObjectConst>(), candidate, error, reserved};
  if (version == 2 && (!compiler.variables(root["variables"].as<JsonArrayConst>()) ||
                       !compiler.pages(root["pages"].as<JsonArrayConst>()))) return false;
  if (!compiler.steps(root["steps"].as<JsonArrayConst>(), 0, false)) return false;
  output = std::move(candidate);
  return true;
}
}  // namespace ai_maker
