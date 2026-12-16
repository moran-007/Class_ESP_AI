#pragma once

#include <ArduinoJson.h>
#include <string>

namespace ai_maker {
enum class DashboardAction { None, Save, Start, Stop };

struct DashboardRequest {
  DashboardAction action = DashboardAction::None;
  std::string body;
  std::string authorization;
};

constexpr size_t kDashboardBodyLimit = 768;
bool validDashboard(JsonObjectConst value);
bool validDashboardToken(const std::string& token);
}  // namespace ai_maker
