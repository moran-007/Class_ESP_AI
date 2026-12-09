#include "program_model.h"
#include <ArduinoJson.h>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
void require(bool value, const std::string& message) {
  if (!value) throw std::runtime_error(message);
}
std::string project(const std::string& steps, const std::string& config = R"({"schema_version":1,"servos":[]})") {
  return "{\"schema_version\":1,\"config\":" + config + ",\"steps\":" + steps + "}";
}
ai_maker::ProgramModel accept(const std::string& source) {
  ai_maker::ProgramModel model; std::string error;
  const bool parsed = ai_maker::parseProgram(source, model, error);
  require(parsed, "Expected accepted program: " + error);
  return model;
}
void reject(const std::string& source) {
  ai_maker::ProgramModel model; model.canonical = "unchanged";
  model.schema_version = 9;
  model.variables.push_back({"sentinel", -8, 3, 50});
  model.pages.push_back({"sentinel", {{"sentinel", "{}", 4}}});
  model.instructions.push_back({"sentinel", "{}", 7}); std::string error;
  require(!ai_maker::parseProgram(source, model, error), "Expected rejected program");
  require(!error.empty(), "Failure supplies an error");
  require(model.canonical == "unchanged" && model.instructions.size() == 1 && model.instructions[0].target == 7,
          "Failed validation must be transactional");
  require(model.schema_version == 9 && model.variables.size() == 1 && model.variables[0].start == -8 &&
          model.pages.size() == 1 && model.pages[0].instructions[0].target == 4,
          "Failure must also preserve schema2 declarations");
}
const std::string screen = R"({"schema_version":1,"servos":[],"display":{"panel":"st7735s_128x160","sck":4,"mosi":5,"cs":15,"dc":7,"rst":6,"backlight":16,"rotation":1,"invert":false,"brightness":60}})";
const std::string servo = R"({"schema_version":1,"servos":[{"name":"arm","pin":14,"min_angle":30,"max_angle":150,"min_pulse_us":1000,"max_pulse_us":2000}]})";
void valid_flat_program_and_canonical_roundtrip() {
  const auto model = accept(project(R"([{"op":"led.set","args":{"red":8,"green":3,"blue":0}},{"op":"wait","args":{"ms":1000}},{"op":"led.off","args":{}}])"));
  require(model.instructions.size() == 3 && model.instructions[1].op == "wait", "Flat instructions preserve order");
  require(accept(model.canonical).canonical == model.canonical, "Canonical roundtrip");
  require(model.config_json == R"({"schema_version":1,"servos":[]})", "Configuration is retained separately");
}
void conditional_targets_skip_exact_branches() {
  const auto model = accept(project(R"([{"op":"if.digital","args":{"pin":2,"value":0},"then":[{"op":"led.set","args":{"red":8,"green":0,"blue":0}}],"else":[{"op":"led.off","args":{}}]},{"op":"wait","args":{"ms":1}}])"));
  require(model.instructions.size() == 5 && model.instructions[0].target == 3, "False target starts else");
  require(model.instructions[2].op == "jump" && model.instructions[2].target == 4, "True branch skips else");
  require(model.instructions[4].op == "wait", "Following instruction remains reachable");
  const auto no_else = accept(project(R"([{"op":"if.analog","args":{"pin":1,"operator":">=","value":2048},"then":[{"op":"led.off","args":{}}]}])"));
  require(no_else.instructions[0].target == no_else.instructions.size(), "No-else target reaches end");
}
void strict_json_shape_types_and_unknown_operations() {
  for (const auto& source : {"{}", "[]", "null", "{\"schema_version\":true,\"config\":{},\"steps\":[]}"}) reject(source);
  reject(project("[]")); reject(project(R"([{"op":"jump","args":{}}])"));
  reject(project(R"([{"op":"wait","args":{"ms":true}}])"));
  reject(project(R"([{"op":"wait","args":{"ms":1.0}}])"));
  reject(project(R"([{"op":"wait","args":{"ms":"1"}}])"));
  reject(project(R"([{"op":"wait","args":{"ms":0}}])"));
  reject(project(R"([{"op":"wait","args":{"ms":60001}}])"));
  reject(project(R"([{"op":"led.off","args":{},"extra":1}])"));
  reject(project(R"([{"op":"led.set","args":{"red":0,"green":0,"blue":33}}])"));
  reject(project(R"([{"op":"led.off","args":null}])"));
  reject(project(R"([{"op":"led.off","args":{}},{"op":"network.request","args":{}}])"));
  reject(project(R"([{"op":"led.off","args":{}}])") + "{}");
  reject(project(R"([{"op":"led.off","args":{}}])") + std::string(1, '\0'));
}
void pin_modes_conditions_and_mapping_ownership() {
  accept(project(R"([{"op":"gpio.setup","args":{"pin":2,"mode":"input_pullup"}},{"op":"gpio.setup","args":{"pin":12,"mode":"output"}},{"op":"gpio.write","args":{"pin":12,"value":1}},{"op":"gpio.release","args":{"pin":12}},{"op":"pwm.write","args":{"pin":17,"duty":25}}])"));
  for (int pin : {19, 26, 46, 48, 22}) reject(project("[{\"op\":\"gpio.setup\",\"args\":{\"pin\":" + std::to_string(pin) + ",\"mode\":\"output\"}}]"));
  reject(project(R"([{"op":"gpio.setup","args":{"pin":2,"mode":"analog"}}])"));
  reject(project(R"([{"op":"gpio.write","args":{"pin":12,"value":true}}])"));
  reject(project(R"([{"op":"pwm.write","args":{"pin":17,"duty":101}}])"));
  reject(project(R"([{"op":"gpio.setup","args":{"pin":4,"mode":"output"}}])", screen));
  reject(project(R"([{"op":"if.digital","args":{"pin":14,"value":0},"then":[{"op":"led.off","args":{}}]}])", servo));
  reject(project(R"([{"op":"if.analog","args":{"pin":21,"operator":">","value":0},"then":[{"op":"led.off","args":{}}]}])"));
  reject(project(R"([{"op":"if.analog","args":{"pin":1,"operator":"contains","value":0},"then":[{"op":"led.off","args":{}}]}])"));
  for (const auto* operation : {"<", "<=", "==", "!=", ">=", ">"})
    accept(project(std::string(R"([{"op":"if.analog","args":{"pin":1,"operator":")") + operation + R"(","value":4095},"then":[{"op":"led.off","args":{}}],"else":[]}])"));
  reject(project(R"([{"op":"if.digital","args":{"pin":2,"value":0},"then":[]}])"));
}
void display_geometry_utf8_and_servo_calibration() {
  accept(project(R"([{"op":"display.begin","args":{}},{"op":"display.fill","args":{"color":0}},{"op":"display.text","args":{"text":"你好","x":8,"y":8,"color":65535}},{"op":"display.rect","args":{"x":8,"y":40,"width":80,"height":20,"color":65535,"filled":true}},{"op":"display.line","args":{"x0":0,"y0":0,"x1":159,"y1":127,"color":0}},{"op":"display.brightness","args":{"percent":20}},{"op":"display.release","args":{}}])", screen));
  reject(project(R"([{"op":"display.begin","args":{}}])"));
  reject(project(R"([{"op":"display.text","args":{"text":"bad\u0000text","x":0,"y":0,"color":0}}])", screen));
  reject(project(R"([{"op":"display.text","args":{"text":"x","x":160,"y":0,"color":0}}])", screen));
  reject(project(R"([{"op":"display.rect","args":{"x":159,"y":0,"width":2,"height":1,"color":0,"filled":true}}])", screen));
  reject(project(R"([{"op":"display.begin","args":{}}])", R"({"schema_version":1,"servos":[5],"display":true})"));
  accept(project(R"([{"op":"servo.move","args":{"device":"arm","angle":90}},{"op":"servo.release","args":{"device":"arm"}}])", servo));
  reject(project(R"([{"op":"servo.move","args":{"device":"arm","angle":20}}])", servo));
  reject(project(R"([{"op":"servo.release","args":{"device":"other"}}])", servo));
  reject(project(R"([{"op":"servo.move","args":{"device":"arm","angle":90}}])"));
}
void bounds_and_conditional_depth_are_enforced() {
  std::string steps = "[";
  for (int i = 0; i < 64; ++i) { if (i) steps += ','; steps += R"({"op":"led.off","args":{}})"; }
  accept(project(steps + "]"));
  reject(project(steps + R"(,{"op":"led.off","args":{}}])"));
  std::string nested = R"([{"op":"led.off","args":{}}])";
  for (int i = 0; i < 4; ++i) nested = R"([{"op":"if.digital","args":{"pin":2,"value":0},"then":)" + nested + "}]";
  accept(project(nested));
  reject(project(R"([{"op":"if.digital","args":{"pin":2,"value":0},"then":)" + nested + "}]"));
  reject(std::string(ai_maker::kMaxProgramBytes + 1, ' '));
}
std::string project2(const std::string& steps, const std::string& variables = "[]", const std::string& pages = "[]",
                     const std::string& config = screen) {
  return "{\"schema_version\":2,\"config\":" + config + ",\"variables\":" + variables + ",\"pages\":" + pages + ",\"steps\":" + steps + "}";
}
const std::string variable = R"({"name":"count","start":0,"step":1,"interval_ms":1000})";
const std::string value_field = R"({"op":"display.value","args":{"name":"count","x":0,"y":0,"width":80,"height":16,"color":65535,"background":0}})";
std::string page(const std::string& steps, const std::string& id = "count_page") {
  return "{\"id\":\"" + id + "\",\"steps\":" + steps + "}";
}
std::string replaced(std::string text, const std::string& from, const std::string& to) {
  const auto at = text.find(from); require(at != std::string::npos, "Replacement fixture exists");
  text.replace(at, from.size(), to); return text;
}
void schema2_pages_variables_and_condition_targets() {
  const auto source = project2(R"([{"op":"pages.show","args":{"id":"count_page"}},{"op":"variable.set","args":{"name":"count","value":-5}},{"op":"variable.add","args":{"name":"count","delta":-1}},{"op":"if.variable","args":{"name":"count","operator":"<","value":0},"then":[{"op":"led.off","args":{}}],"else":[{"op":"wait","args":{"ms":50}}]}])",
      "[" + variable + "]", "[" + page("[" + value_field + "]") + "]");
  const auto model = accept(source);
  require(model.schema_version == 2 && model.variables.size() == 1 && model.variables[0].name == "count" &&
          model.variables[0].start == 0 && model.variables[0].step == 1 && model.variables[0].interval_ms == 1000,
          "Variable declarations compile with exact integer values");
  require(model.pages.size() == 1 && model.pages[0].id == "count_page" && model.pages[0].instructions.size() == 1 &&
          model.pages[0].instructions[0].op == "display.value", "Named pages compile separately from main instructions");
  require(model.instructions.size() == 7 && model.instructions[3].target == 6, "Variable condition compiles exact false target");
  require(model.instructions[5].op == "jump" && model.instructions[5].target == 7, "Variable condition skips else");
  require(accept(model.canonical).canonical == model.canonical, "Schema2 canonical roundtrip");
  accept(project2(R"([{"op":"led.off","args":{}}])"));
  for (const auto* operation : {"<", "<=", "==", "!=", ">=", ">"})
    accept(project2(std::string(R"([{"op":"if.variable","args":{"name":"count","operator":")") + operation +
        R"(","value":-9223372036854775808},"then":[{"op":"led.off","args":{}}],"else":[]}])", "[" + variable + "]"));
  reject(project2(R"([{"op":"if.variable","args":{"name":"count","operator":"contains","value":0},"then":[{"op":"led.off","args":{}}]}])", "[" + variable + "]"));
  for (const auto& step : {R"({"op":"pages.show","args":{"id":"count_page"}})",
       R"({"op":"variable.set","args":{"name":"count","value":1}})",
       R"({"op":"variable.add","args":{"name":"count","delta":1}})",
       R"({"op":"if.variable","args":{"name":"count","operator":"==","value":0},"then":[{"op":"led.off","args":{}}]})"})
    reject(project("[" + std::string(step) + "]", screen));
}
void schema2_integer_types_ranges_and_names() {
  const auto source = [&](const std::string& item) { return project2(R"([{"op":"led.off","args":{}}])", "[" + item + "]"); };
  for (const auto* start : {"-9223372036854775808", "9223372036854775807"})
    accept(source(replaced(variable, "\"start\":0", std::string("\"start\":") + start)));
  for (const auto* start : {"-9223372036854775809", "9223372036854775808", "18446744073709551615", "true", "1.0", "1e0", "\"1\"", "null"})
    reject(source(replaced(variable, "\"start\":0", std::string("\"start\":") + start)));
  for (const auto* step : {"-2147483648", "2147483647", "0"})
    accept(source(replaced(variable, "\"step\":1", std::string("\"step\":") + step)));
  for (const auto* step : {"-2147483649", "2147483648", "true", "1.0", "\"1\""})
    reject(source(replaced(variable, "\"step\":1", std::string("\"step\":") + step)));
  accept(source(R"({"name":"a","start":0,"step":0,"interval_ms":0})"));
  reject(source(replaced(variable, "1000", "0")));
  for (const auto* interval : {"50", "60000"}) accept(source(replaced(variable, "1000", interval)));
  for (const auto* interval : {"-1", "1", "49", "60001", "true", "50.0", "\"50\""}) reject(source(replaced(variable, "1000", interval)));
  for (const auto* id : {"", "1count", "bad-name", "abcdefghijklmnopqrstuvwxy", "nul\\u0000tail"})
    reject(source(replaced(variable, "count", id)));
  reject(source(replaced(variable, "\"name\"", "\"extra\"")));
  reject(source(replaced(variable, "\"step\":1", "\"step\":1,\"extra\":0")));
  reject(project2(R"([{"op":"led.off","args":{}}])", "[" + variable + "," + variable + "]"));
}
void schema2_page_actions_references_and_regions() {
  const auto source = [&](const std::string& fields) { return project2(R"([{"op":"pages.show","args":{"id":"count_page"}}])", "[" + variable + "]", "[" + page("[" + fields + "]") + "]"); };
  accept(source(R"({"op":"display.fill","args":{"color":0}},{"op":"display.text","args":{"text":"计数","x":0,"y":40,"color":65535}},{"op":"display.rect","args":{"x":0,"y":0,"width":80,"height":16,"color":0,"filled":true}},{"op":"display.line","args":{"x0":0,"y0":20,"x1":159,"y1":20,"color":65535}},)" + value_field));
  accept(source(value_field + "," + replaced(value_field, "\"x\":0", "\"x\":80")));
  accept(source(value_field + "," + replaced(value_field, "\"y\":0", "\"y\":16")));
  reject(source(value_field + "," + replaced(value_field, "\"x\":0", "\"x\":79")));
  reject(source(value_field + "," + value_field));
  reject(source(replaced(value_field, "count", "missing")));
  reject(source(replaced(value_field, "\"width\":80", "\"width\":6")));
  accept(source(replaced(value_field, "\"width\":80", "\"width\":7")));
  for (const auto& pair : std::vector<std::pair<std::string, std::string>>{{"\"height\":16", "\"height\":15"}, {"\"width\":80", "\"width\":161"}, {"\"x\":0", "\"x\":-1"}, {"\"y\":0", "\"y\":113"}, {"\"color\":65535", "\"color\":true"}})
    reject(source(replaced(value_field, pair.first, pair.second)));
  for (const auto* step : {R"({"op":"display.begin","args":{}})", R"({"op":"display.release","args":{}})",
       R"({"op":"display.brightness","args":{"percent":50}})", R"({"op":"wait","args":{"ms":50}})",
       R"({"op":"gpio.write","args":{"pin":12,"value":1}})", R"({"op":"variable.add","args":{"name":"count","delta":1}})"}) reject(source(step));
  reject(project2(R"([{"op":"pages.show","args":{"id":"missing"}}])"));
  reject(project2(R"([{"op":"display.value","args":{"name":"count","x":0,"y":0,"width":7,"height":16,"color":0,"background":0}}])", "[" + variable + "]"));
  reject(project2(R"([{"op":"display.counter","args":{"name":"count","start":0,"step":1,"interval_ms":1000,"x":0,"y":0,"width":144,"height":16,"color":65535,"background":0}}])"));
}
void schema2_root_limits_and_reference_validation() {
  const auto base = project2(R"([{"op":"led.off","args":{}}])");
  reject(replaced(base, ",\"variables\":[]", "")); reject(replaced(base, ",\"pages\":[]", ""));
  reject(replaced(base, "\"pages\":[]", "\"pages\":{}"));
  reject(replaced(base, "\"variables\":[]", "\"variables\":null"));
  reject(replaced(base, "\"schema_version\":2", "\"schema_version\":2,\"extra\":0"));
  std::string variables = "[", pages = "[";
  for (int i = 0; i < 8; ++i) {
    if (i) { variables += ','; pages += ','; }
    variables += replaced(variable, "count", "v" + std::to_string(i));
    pages += page(R"([{"op":"display.fill","args":{"color":0}}])", "p" + std::to_string(i));
  }
  accept(project2(R"([{"op":"led.off","args":{}}])", variables + "]", pages + "]"));
  reject(project2(R"([{"op":"led.off","args":{}}])", variables + "," + replaced(variable, "count", "ninth") + "]"));
  reject(project2(R"([{"op":"led.off","args":{}}])", "[]", pages + "," + page(R"([{"op":"display.fill","args":{"color":0}}])", "ninth") + "]"));
  reject(project2(R"([{"op":"led.off","args":{}}])", "[]", "[" + page("[]") + "]"));
  reject(project2(R"([{"op":"led.off","args":{}}])", "[]", "[" + page(R"([{"op":"display.fill","args":{"color":0}}])") + "," + page(R"([{"op":"display.fill","args":{"color":0}}])") + "]"));
  for (const auto* action : {R"({"op":"variable.set","args":{"name":"missing","value":0}})", R"({"op":"variable.add","args":{"name":"missing","delta":1}})",
       R"({"op":"if.variable","args":{"name":"missing","operator":"==","value":0},"then":[{"op":"led.off","args":{}}]})"}) reject(project2("[" + std::string(action) + "]"));
  for (const auto* literal : {"true", "1.0", "\"1\"", "9223372036854775808", "-9223372036854775809"})
    reject(project2(std::string(R"([{"op":"variable.set","args":{"name":"count","value":)") + literal + "}}]", "[" + variable + "]"));
  for (const auto* literal : {"true", "1.0", "\"1\"", "2147483648", "-2147483649"})
    reject(project2(std::string(R"([{"op":"variable.add","args":{"name":"count","delta":)") + literal + "}}]", "[" + variable + "]"));
  std::string fields = "[";
  for (int i = 0; i < 63; ++i) { if (i) fields += ','; fields += R"({"op":"display.fill","args":{"color":0}})"; }
  accept(project2(R"([{"op":"led.off","args":{}}])", "[]", "[" + page(fields + "]") + "]"));
  reject(project2(R"([{"op":"led.off","args":{}},{"op":"led.off","args":{}}])", "[]", "[" + page(fields + "]") + "]"));
  std::string nested = R"([{"op":"led.off","args":{}}])";
  for (int i = 0; i < 4; ++i) nested = R"([{"op":"if.variable","args":{"name":"count","operator":"==","value":0},"then":)" + nested + "}]";
  accept(project2(nested, "[" + variable + "]"));
  reject(project2(R"([{"op":"if.variable","args":{"name":"count","operator":"==","value":0},"then":)" + nested + "}]", "[" + variable + "]"));
  const auto empty_screen = R"({"schema_version":1,"servos":[]})";
  reject(project2(R"([{"op":"led.off","args":{}}])", "[]", "[" + page(R"([{"op":"display.fill","args":{"color":0}}])") + "]", empty_screen));
}

const std::string clock_field = R"({"op":"display.clock","args":{"x":0,"y":0,"width":56,"height":16,"color":65535,"background":0,"format":"time"}})";
std::string clockProject(const std::string& fields, const std::string& config = screen,
                         const std::string& variables = "[]") {
  return project2(R"([{"op":"pages.show","args":{"id":"count_page"}}])", variables,
                  "[" + page("[" + fields + "]") + "]", config);
}
std::string clockArg(const std::string& key, const std::string& literal) {
  // Preserve the numeric/string JSON lexeme so1.0, bool and embedded NUL are
  // tested as supplied on the wire, rather than normalized by a serializer.
  std::string field = clock_field;
  const auto marker = "\"" + key + "\":";
  const auto at = field.find(marker); require(at != std::string::npos, "Clock argument fixture exists");
  const auto begin = at + marker.size();
  const auto end = field.find_first_of(",}", begin);
  field.replace(begin, end - begin, literal);
  return field;
}

void schema2_clock_formats_compile_without_host_time_or_variables() {
  for (const auto* format : {"time", "date", "datetime"}) {
    auto field = replaced(clock_field, "\"format\":\"time\"", std::string("\"format\":\"") + format + "\"");
    if (std::string(format) != "time") field = replaced(field, "\"width\":56", "\"width\":70");
    if (std::string(format) == "datetime") field = replaced(field, "\"height\":16", "\"height\":32");
    const auto model = accept(clockProject(field));
    require(model.schema_version == 2 && model.variables.empty() && !model.has_counter,
            "A pure clock page does not declare or consume an integer counter");
    require(model.pages.size() == 1 && model.pages[0].instructions.size() == 1 &&
            model.pages[0].instructions[0].op == "display.clock", "Clock remains a page instruction");
    JsonDocument args;
    require(!deserializeJson(args, model.pages[0].instructions[0].args_json) && args["format"] == format &&
            args.as<JsonObjectConst>().size() == 7, "Only validated clock format and display arguments are compiled");
    require(accept(model.canonical).canonical == model.canonical, "Clock schema2 model canonical roundtrip");
  }
  const auto old = accept(project(R"([{"op":"led.off","args":{}}])"));
  require(old.schema_version == 1 && old.pages.empty() && old.variables.empty(), "Old schema1 models stay unchanged");
  const auto values = accept(clockProject(value_field, screen, "[" + variable + "]"));
  require(values.pages[0].instructions[0].op == "display.value" && values.variables.size() == 1,
          "Existing schema2 variable pages remain accepted");
}

void schema2_clock_rejects_unknown_format_fields_and_noninteger_geometry() {
  for (const auto* literal : {"\"\"", "\"TIME\"", "\"Date\"", "\"%H:%M:%S\"", "\"date_time\"",
       "\"time\\u0000tail\"", "\"datetime\\n\"", "true", "0", "null", "[]", "{}"})
    reject(clockProject(clockArg("format", literal)));
  for (const auto* key : {"x", "y", "width", "height", "color", "background", "format"}) {
    JsonDocument field; require(!deserializeJson(field, clock_field), "Clock fixture parses");
    field["args"].remove(key);
    std::string source; serializeJson(field, source);
    reject(clockProject(source));
  }
  reject(clockProject(replaced(clock_field, "\"format\":\"time\"", "\"format\":\"time\",\"timestamp\":20261202")));
  reject(clockProject(replaced(clock_field, "\"format\":\"time\"", "\"format\":\"time\",\"name\":\"count\"")));
  reject(clockProject(replaced(clock_field, "\"op\":\"display.clock\"", "\"op\":\"display.clock\",\"extra\":true")));
  for (const auto* key : {"x", "y", "width", "height", "color", "background"})
    for (const auto* literal : {"true", "1.0", "1e0", "\"1\"", "null", "2147483648"})
      reject(clockProject(clockArg(key, literal)));
  for (const auto* key : {"color", "background"}) {
    reject(clockProject(clockArg(key, "-1"))); reject(clockProject(clockArg(key, "65536")));
    accept(clockProject(clockArg(key, "0"))); accept(clockProject(clockArg(key, "65535")));
  }
}

void schema2_clock_minimum_dimensions_and_rotated_screen_bounds() {
  reject(clockProject(clockArg("width", "55"))); reject(clockProject(clockArg("height", "15")));
  const auto date = replaced(clock_field, "\"format\":\"time\"", "\"format\":\"date\"");
  reject(clockProject(replaced(date, "\"width\":56", "\"width\":69")));
  accept(clockProject(replaced(date, "\"width\":56", "\"width\":70")));
  auto datetime = replaced(clock_field, "\"format\":\"time\"", "\"format\":\"datetime\"");
  datetime = replaced(datetime, "\"width\":56", "\"width\":70");
  reject(clockProject(datetime));
  reject(clockProject(replaced(datetime, "\"height\":16", "\"height\":31")));
  datetime = replaced(datetime, "\"height\":16", "\"height\":32");
  accept(clockProject(datetime));
  reject(clockProject(replaced(datetime, "\"width\":70", "\"width\":69")));
  for (const auto* key : {"x", "y", "width", "height"}) reject(clockProject(clockArg(key, "-1")));
  for (int rotation = 0; rotation < 4; ++rotation) {
    const auto config = replaced(screen, "\"rotation\":1", "\"rotation\":" + std::to_string(rotation));
    const int width = rotation % 2 ? 160 : 128, height = rotation % 2 ? 128 : 160;
    auto edge = clockArg("x", std::to_string(width - 56));
    edge = replaced(edge, "\"y\":0", "\"y\":" + std::to_string(height - 16));
    accept(clockProject(edge, config));
    reject(clockProject(replaced(edge, "\"x\":" + std::to_string(width - 56),
                                        "\"x\":" + std::to_string(width - 55)), config));
    reject(clockProject(replaced(edge, "\"y\":" + std::to_string(height - 16),
                                        "\"y\":" + std::to_string(height - 15)), config));
    auto two_lines = replaced(datetime, "\"x\":0", "\"x\":" + std::to_string(width - 70));
    two_lines = replaced(two_lines, "\"y\":0", "\"y\":" + std::to_string(height - 32));
    accept(clockProject(two_lines, config));
    reject(clockProject(replaced(two_lines, "\"height\":32", "\"height\":33"), config));
  }
  reject(clockProject(clock_field, R"({"schema_version":1,"servos":[]})"));
}

void schema2_clock_and_value_regions_share_overlap_rules() {
  const auto variables = "[" + variable + "]";
  const auto adjacent = clockArg("x", "80"), overlap = clockArg("x", "79");
  accept(clockProject(value_field + "," + adjacent, screen, variables));
  accept(clockProject(adjacent + "," + value_field, screen, variables));
  reject(clockProject(value_field + "," + overlap, screen, variables));
  reject(clockProject(overlap + "," + value_field, screen, variables));
  accept(clockProject(clock_field + "," + clockArg("x", "56")));
  reject(clockProject(clock_field + "," + clockArg("x", "55")));
  accept(clockProject(clock_field + "," + clockArg("y", "16")));
  reject(clockProject(clock_field + "," + clockArg("y", "15")));
  auto datetime = replaced(clock_field, "\"format\":\"time\"", "\"format\":\"datetime\"");
  datetime = replaced(replaced(datetime, "\"width\":56", "\"width\":70"), "\"height\":16", "\"height\":32");
  reject(clockProject(datetime + "," + clockArg("y", "31")));
  accept(clockProject(datetime + "," + clockArg("y", "32")));
  const auto static_shape = R"({"op":"display.rect","args":{"x":0,"y":0,"width":80,"height":32,"color":0,"filled":true}})";
  accept(clockProject(std::string(static_shape) + "," + clock_field));
  accept(project2(R"([{"op":"pages.show","args":{"id":"first"}}])", "[]",
      "[" + page("[" + clock_field + "]", "first") + "," + page("[" + clock_field + "]", "second") + "]"));
}

void clock_is_page_only_and_uses_existing_step_and_byte_budgets() {
  reject(project("[" + clock_field + "]", screen));
  reject(project2("[" + clock_field + "]"));
  const auto branch = R"([{"op":"if.digital","args":{"pin":2,"value":0},"then":[)" + clock_field + "]}]";
  reject(project(branch, screen)); reject(project2(branch));
  reject(project2(R"([{"op":"if.variable","args":{"name":"count","operator":"==","value":0},"then":[)" +
                  clock_field + "]}]", "[" + variable + "]"));
  std::string fields = clock_field;
  for (int i = 0; i < 62; ++i) fields += R"(,{"op":"display.fill","args":{"color":0}})";
  const auto exact = clockProject(fields);
  require(exact.size() <= ai_maker::kMaxProgramBytes, "64-node clock fixture independently fits byte budget");
  require(accept(exact).pages[0].instructions.size() == 63, "Clock consumes one of the shared64 source steps");
  reject(clockProject(fields + R"(,{"op":"display.fill","args":{"color":0}})"));
  const auto compact = clockProject(clock_field);
  accept(compact + std::string(ai_maker::kMaxProgramBytes - compact.size(), ' '));
  reject(compact + std::string(ai_maker::kMaxProgramBytes + 1 - compact.size(), ' '));
}
}  // namespace

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
      {"valid_flat_program_and_canonical_roundtrip", valid_flat_program_and_canonical_roundtrip},
      {"conditional_targets_skip_exact_branches", conditional_targets_skip_exact_branches},
      {"strict_json_shape_types_and_unknown_operations", strict_json_shape_types_and_unknown_operations},
      {"pin_modes_conditions_and_mapping_ownership", pin_modes_conditions_and_mapping_ownership},
      {"display_geometry_utf8_and_servo_calibration", display_geometry_utf8_and_servo_calibration},
      {"bounds_and_conditional_depth_are_enforced", bounds_and_conditional_depth_are_enforced},
      {"schema2_pages_variables_and_condition_targets", schema2_pages_variables_and_condition_targets},
      {"schema2_integer_types_ranges_and_names", schema2_integer_types_ranges_and_names},
      {"schema2_page_actions_references_and_regions", schema2_page_actions_references_and_regions},
      {"schema2_root_limits_and_reference_validation", schema2_root_limits_and_reference_validation},
      {"schema2_clock_formats_compile_without_host_time_or_variables", schema2_clock_formats_compile_without_host_time_or_variables},
      {"schema2_clock_rejects_unknown_format_fields_and_noninteger_geometry", schema2_clock_rejects_unknown_format_fields_and_noninteger_geometry},
      {"schema2_clock_minimum_dimensions_and_rotated_screen_bounds", schema2_clock_minimum_dimensions_and_rotated_screen_bounds},
      {"schema2_clock_and_value_regions_share_overlap_rules", schema2_clock_and_value_regions_share_overlap_rules},
      {"clock_is_page_only_and_uses_existing_step_and_byte_budgets", clock_is_page_only_and_uses_existing_step_and_byte_budgets}};
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& e) { ++failures; std::cout << "FAIL " << test.first << ": " << e.what() << '\n'; }
  }
  std::cout << tests.size() << " program-model groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
