#include "teaching_reset.h"
#include <Preferences.h>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
using Fault = Preferences::Fault;
constexpr const char* data_space = "ai-maker-v1";
constexpr const char* system_space = "ai-maker-sys";
const std::string wifi = R"({"ssid":"class","password":"opaque-test-value"})";
void require(bool value, const char* message) { if (!value) throw std::runtime_error(message); }
Preferences openData() { Preferences data; require(data.begin(data_space, false), "open data"); return data; }
void seed(bool with_wifi = true) {
  Preferences::reset();
  for (const char* key : {"state", "program", "page0", "page1", "future-user-key"})
    Preferences::seedString(data_space, key, "user-data");
  if (with_wifi) Preferences::seedString(data_space, "wifi", wifi);
  Preferences::seedString(system_space, "recovery", "system-data");
  Preferences::seedString("unrelated", "state", "other-project");
}
bool pending() { return Preferences::exists(system_space, "pending"); }
void clean(bool kept, const std::string& expected = wifi) {
  for (const char* key : {"state", "program", "page0", "page1", "future-user-key"})
    require(!Preferences::exists(data_space, key), "all user data including future keys cleared");
  require(Preferences::exists(data_space, "wifi") == kept, "wifi existence follows policy");
  if (kept) require(Preferences::stringAt(data_space, "wifi") == expected, "wifi restored exactly");
  require(Preferences::stringAt(system_space, "recovery") == "system-data", "system metadata retained");
  require(Preferences::stringAt("unrelated", "state") == "other-project", "other namespace retained");
  require(!pending(), "successful operation removes marker");
}
void recover_without_pending_is_read_only() {
  seed(); auto data = openData();
  require(ai_maker::recoverTeachingReset(data), "no pending task succeeds");
  require(Preferences::exists(data_space, "state") && Preferences::operations.empty(), "boot without marker never clears");
}
void full_reset_and_keep_wifi_policies() {
  seed(); auto data = openData(); require(ai_maker::resetTeachingData(data, false), "full reset succeeds"); clean(false);
  seed(); data = openData(); require(ai_maker::resetTeachingData(data, true), "keep wifi reset succeeds"); clean(true);
  seed(false); data = openData(); require(ai_maker::resetTeachingData(data, true), "missing wifi remains missing"); clean(false);
  for (const auto& value : {std::string(), std::string(256, 'w')}) {
    seed(); Preferences::seedString(data_space, "wifi", value); data = openData();
    require(ai_maker::resetTeachingData(data, true), "bounded raw wifi preserved"); clean(true, value);
  }
}
void marker_begin_write_and_readback_fail_before_erasing() {
  for (const auto& fault : std::vector<std::pair<std::string, Fault>>{
      {"begin:ai-maker-sys", Fault::Fail}, {"putBytes:ai-maker-sys:pending", Fault::Fail},
      {"putBytes:ai-maker-sys:pending", Fault::NoEffect}, {"putBytes:ai-maker-sys:pending", Fault::Corrupt},
      {"getBytes:ai-maker-sys:pending", Fault::Fail}}) {
    seed(); auto data = openData(); Preferences::fault(fault.first, fault.second);
    require(!ai_maker::resetTeachingData(data, true), "marker failure reported");
    require(Preferences::exists(data_space, "state") && Preferences::stringAt(data_space, "wifi") == wifi,
            "no clear until marker is durable and read back");
  }
}
void invalid_wifi_does_not_start_a_reset_when_preserving() {
  for (bool wrong_type : {false, true}) {
    seed(); auto data = openData();
    if (wrong_type) Preferences::seedBlob(data_space, "wifi", {1, 2, 3});
    else Preferences::seedString(data_space, "wifi", std::string(257, 'x'));
    require(!ai_maker::resetTeachingData(data, true), "invalid raw wifi rejected before marker");
    require(Preferences::exists(data_space, "state") && !pending(), "failed wifi backup preserves user data");
    require(ai_maker::resetTeachingData(data, false), "full reset may clear malformed wifi"); clean(false);
  }
}
void failures_leave_marker_for_idempotent_boot_recovery() {
  for (const auto& fault : std::vector<std::pair<std::string, Fault>>{
      {"clear:ai-maker-v1", Fault::Fail}, {"clear:ai-maker-v1", Fault::NoEffect},
      {"putString:ai-maker-v1:wifi", Fault::Fail}, {"putString:ai-maker-v1:wifi", Fault::NoEffect},
      {"putString:ai-maker-v1:wifi", Fault::Corrupt}, {"remove:ai-maker-sys:pending", Fault::Fail},
      {"remove:ai-maker-sys:pending", Fault::FailAfter},
      {"remove:ai-maker-sys:pending", Fault::NoEffect}}) {
    seed(); auto data = openData(); Preferences::fault(fault.first, fault.second);
    require(!ai_maker::resetTeachingData(data, true), "persistent-stage failure reported");
    require(pending(), "failure retains retry marker");
    data.end(); auto reboot = openData();
    require(ai_maker::recoverTeachingReset(reboot), "boot finishes interrupted reset"); clean(true);
    require(ai_maker::recoverTeachingReset(reboot), "completed recovery is idempotent");
  }
}
void power_loss_after_every_commit_preserves_recoverability() {
  for (bool keep : {false, true}) for (int checkpoint = 1; checkpoint <= (keep ? 4 : 3); ++checkpoint) {
    seed(); auto data = openData(); Preferences::power_after = checkpoint;
    bool cut = false;
    try { ai_maker::resetTeachingData(data, keep); } catch (const Preferences::PowerLoss&) { cut = true; }
    require(cut, "power loss reached every persistent boundary");
    Preferences::power_after = -1; data.end(); auto reboot = openData();
    require(ai_maker::recoverTeachingReset(reboot), "power-cut task is recoverable"); clean(keep);
  }
}
void corrupt_or_unreadable_marker_cannot_erase_data() {
  seed(); auto data = openData(); Preferences::fault("clear:ai-maker-v1", Fault::Fail);
  require(!ai_maker::resetTeachingData(data, true) && pending(), "obtain committed pending task");
  const auto original = Preferences::stores[system_space]["pending"];
  for (size_t index = 0; index < original.bytes.size(); ++index) {
    Preferences::stores[system_space]["pending"] = original;
    Preferences::stores[system_space]["pending"].bytes[index] ^= 1;
    require(!ai_maker::recoverTeachingReset(data), "every one-byte marker corruption rejected");
    require(Preferences::exists(data_space, "state") && pending(), "corrupt marker retains all data");
  }
  for (const auto& bytes : {std::vector<uint8_t>(), std::vector<uint8_t>(300, 0), std::vector<uint8_t>{1, 2, 3}}) {
    Preferences::seedBlob(system_space, "pending", bytes);
    require(!ai_maker::recoverTeachingReset(data) && Preferences::exists(data_space, "state"), "bad marker length cannot clear data");
  }
  Preferences::seedString(system_space, "pending", "not-a-task");
  require(!ai_maker::recoverTeachingReset(data), "wrong marker type rejected");
  Preferences::stores[system_space]["pending"] = original;
  Preferences::fault("getBytes:ai-maker-sys:pending", Fault::Fail);
  require(!ai_maker::recoverTeachingReset(data) && Preferences::exists(data_space, "state"), "unreadable marker cannot clear");
}
void a_new_request_finishes_the_original_pending_policy_first() {
  seed(); auto data = openData(); Preferences::fault("putString:ai-maker-v1:wifi", Fault::Fail);
  require(!ai_maker::resetTeachingData(data, true) && pending(), "interrupted wifi restoration");
  require(!Preferences::exists(data_space, "wifi"), "wifi is temporarily absent after clear");
  require(ai_maker::resetTeachingData(data, true), "new reset cannot replace original wifi backup with missing data"); clean(true);
}
}  // namespace

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
      {"recover_without_pending_is_read_only", recover_without_pending_is_read_only},
      {"full_reset_and_keep_wifi_policies", full_reset_and_keep_wifi_policies},
      {"marker_begin_write_and_readback_fail_before_erasing", marker_begin_write_and_readback_fail_before_erasing},
      {"invalid_wifi_does_not_start_a_reset_when_preserving", invalid_wifi_does_not_start_a_reset_when_preserving},
      {"failures_leave_marker_for_idempotent_boot_recovery", failures_leave_marker_for_idempotent_boot_recovery},
      {"power_loss_after_every_commit_preserves_recoverability", power_loss_after_every_commit_preserves_recoverability},
      {"corrupt_or_unreadable_marker_cannot_erase_data", corrupt_or_unreadable_marker_cannot_erase_data},
      {"a_new_request_finishes_the_original_pending_policy_first", a_new_request_finishes_the_original_pending_policy_first}};
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cout << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " teaching-reset groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
