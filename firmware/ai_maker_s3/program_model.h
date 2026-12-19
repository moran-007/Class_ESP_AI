#pragma once

#include <cstddef>
#include <bitset>
#include <cstdint>
#include <string>
#include <vector>

namespace ai_maker {
constexpr size_t kMaxProgramBytes = 3072;

struct ProgramInstruction {
  std::string op;
  std::string args_json;
  size_t target = 0;
};

struct ProgramVariableSpec {
  std::string name;
  int64_t start = 0;
  int32_t step = 0;
  uint32_t interval_ms = 0;
};

struct ProgramPage {
  std::string id;
  // Page-only dynamic value/clock fields use the same validated args payload
  // as static drawing; no host timestamp or Python callable is stored here.
  std::vector<ProgramInstruction> instructions;
};

struct ProgramModel {
  int schema_version = 1;
  std::string canonical;
  std::string config_json;
  std::vector<ProgramInstruction> instructions;
  std::vector<ProgramVariableSpec> variables;
  std::vector<ProgramPage> pages;
  bool has_counter = false;
  std::string test_kind;
};

// Pure validation/compilation. The caller must also validate config with the
// device's current board/resource policy. Failure leaves output unchanged.
bool parseProgram(const std::string& source, ProgramModel& output, std::string& error,
                  const std::bitset<49>& reserved = {});
}  // namespace ai_maker
