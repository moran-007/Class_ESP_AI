#include "device_core.h"

namespace ai_maker {
void DeviceCore::dispatchRestore(JsonObjectConst args, JsonDocument& response) {
  const auto reject = [&](const char* code, const char* message) {
    response["ok"] = false; response["code"] = code;
    response["message"] = message; response.remove("data");
  };
  if (args.size() != 2 || !args["keep_wifi"].is<bool>() || !args["boot_original"].is<bool>())
    return reject("INVALID_ARGUMENT", "Expected boolean keep_wifi and boot_original only");
  if (!hardware_.userDataResetAvailable())
    return reject("UNSUPPORTED_CAPABILITY", "Teaching data reset is unavailable");
  const bool keep_wifi = args["keep_wifi"], original = args["boot_original"];
  // Refuse a missing/wrong recovery image before destroying any user data.
  if (original && (!hardware_.recoveryBootAvailable() || !hardware_.validateOriginalFirmware()))
    return reject("RECOVERY_NOT_READY", "Original firmware is missing, invalid, running already, or uses another layout");
  // Once cleanup starts, no automatic task or later configuration write may
  // republish stale RAM data. Retry and diagnostics remain available.
  reset_pending_ = true;
  if (!stopOutputs())
    return reject("HARDWARE_ERROR", "Outputs could not be released; user data was not erased");
  if (kUnifiedBoard && dashboard_active_) {
    if (!hardware_.stopDashboard())
      return reject("HARDWARE_ERROR", "Dashboard could not be stopped; user data was not erased");
    dashboard_active_ = false;
  }
  if (hardware_.wifiAvailable() && !hardware_.stopWifi())
    return reject("HARDWARE_ERROR", "Wi-Fi could not be stopped; user data was not erased");
  wifi_connecting_ = wifi_retry_ = false; wifi_ip_.clear();
  if (!hardware_.resetUserData(keep_wifi)) {
    maintenance_ = storage_fault_ = true;
    return reject("STORAGE_ERROR", "User data reset was not confirmed; pending reset is retained for recovery");
  }
  if (original && !hardware_.selectOriginalFirmware())
    return reject("HARDWARE_ERROR", "User data was cleared but boot selection was not confirmed; boot target may have changed, reconnect for diagnostics");
  hardware_.scheduleRestart();
  auto data = response["data"].as<JsonObject>();
  data["restored"] = true; data["keep_wifi"] = keep_wifi; data["boot_original"] = original;
  data["reboot_scheduled"] = true;
}
}  // namespace ai_maker
