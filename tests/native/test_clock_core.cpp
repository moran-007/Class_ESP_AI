#include "device_core.h"
#include "fake_hardware.h"
#include <functional>
#include <ctime>
#include <iostream>
#include <stdexcept>
#include <string>
#include <sys/time.h>
#include <utility>
#include <vector>

// Compile the production BoardClock state machine against a small, explicit
// lwIP platform double. The ESP32 build still uses the real headers and APIs.
struct ip_addr_t { unsigned address = 0; };
constexpr int ESP_OK = 0, ERR_OK = 0, ERR_INPROGRESS = -5;
constexpr int LWIP_CORE_LOCK_QUERY_HOLDER = 1, SNTP_OPMODE_POLL = 0, SNTP_MAX_SERVERS = 3;
namespace clock_platform {
using DnsCallback = void (*)(const char*, const ip_addr_t*, void*);
struct PendingDns { std::string name; DnsCallback callback; void* context; };
std::vector<PendingDns> requests;
void (*notification)(struct timeval*) = nullptr;
bool locked = false, active = false, netif_ok = true, allocation_ok = true;
int dns_result = ERR_INPROGRESS;
uint64_t millis = 0;
int64_t current_epoch = 1800000000;
size_t locks = 0, starts = 0, stops = 0, dns_queries = 0, netif_calls = 0;
void check(bool value) { if (!value) throw std::runtime_error("BoardClock violated raw lwIP core-lock contract"); }
void completeDns(bool success, size_t index = 0) {
  auto request = requests.at(index); requests.erase(requests.begin() + index);
  ip_addr_t address{123}; const bool prior = locked; locked = true;
  request.callback(request.name.c_str(), success ? &address : nullptr, request.context); locked = prior;
}
void notify(int64_t epoch) {
  current_epoch = epoch;
  struct timeval received{}; received.tv_sec = static_cast<time_t>(epoch);
  const bool prior = locked; locked = true;
  if (notification) notification(&received);
  locked = prior;
}
void reset() {
  while (!requests.empty()) completeDns(false);
  notification = nullptr; locked = active = false; netif_ok = allocation_ok = true;
  dns_result = ERR_INPROGRESS; millis = 0; current_epoch = 1800000000;
  locks = starts = stops = dns_queries = netif_calls = 0;
}
}
bool sys_thread_tcpip(int) { return clock_platform::locked; }
void clockTestLock() { clock_platform::check(!clock_platform::locked); clock_platform::locked = true; ++clock_platform::locks; }
void clockTestUnlock() { clock_platform::check(clock_platform::locked); clock_platform::locked = false; }
#define LOCK_TCPIP_CORE() clockTestLock()
#define UNLOCK_TCPIP_CORE() clockTestUnlock()
int esp_netif_init() { ++clock_platform::netif_calls; return clock_platform::netif_ok ? ESP_OK : -1; }
int64_t esp_timer_get_time() { return static_cast<int64_t>(clock_platform::millis * 1000); }
int64_t boardClockTestEpoch() { return clock_platform::current_epoch; }
extern "C" void sntp_set_time_sync_notification_cb(void (*callback)(struct timeval*)) {
  clock_platform::check(clock_platform::locked); clock_platform::notification = callback;
}
void sntp_stop() { clock_platform::check(clock_platform::locked); clock_platform::active = false; ++clock_platform::stops; }
void sntp_setoperatingmode(int) { clock_platform::check(clock_platform::locked && !clock_platform::active); }
void sntp_setservername(uint8_t index, const char* name) {
  clock_platform::check(clock_platform::locked && index < SNTP_MAX_SERVERS && name == nullptr);
}
void sntp_setserver(uint8_t index, const ip_addr_t*) { clock_platform::check(clock_platform::locked && index < SNTP_MAX_SERVERS); }
void sntp_init() {
  clock_platform::check(clock_platform::locked && !clock_platform::active);
  ++clock_platform::starts; clock_platform::active = clock_platform::allocation_ok;
}
uint8_t sntp_enabled() { clock_platform::check(clock_platform::locked); return clock_platform::active ? 1 : 0; }
int dns_gethostbyname(const char* name, ip_addr_t* address, clock_platform::DnsCallback callback, void* context) {
  clock_platform::check(clock_platform::locked); ++clock_platform::dns_queries;
  if (clock_platform::dns_result == ERR_INPROGRESS) clock_platform::requests.push_back({name, callback, context});
  else if (clock_platform::dns_result == ERR_OK) address->address = 123;
  return clock_platform::dns_result;
}
#ifdef _WIN32
struct tm* clockTestGmtimeR(const time_t* value, struct tm* output) {
  return gmtime_s(output, value) == 0 ? output : nullptr;
}
#define gmtime_r clockTestGmtimeR
#endif
#define AI_MAKER_CLOCK_TEST_PLATFORM 1
#include "../../firmware/ai_maker_s3/board_clock.cpp"
#undef AI_MAKER_CLOCK_TEST_PLATFORM
#ifdef _WIN32
#undef gmtime_r
#endif
#undef LOCK_TCPIP_CORE
#undef UNLOCK_TCPIP_CORE

namespace {
void require(bool value, const std::string& message) { if (!value) throw std::runtime_error(message); }
std::string json(JsonVariantConst value) { std::string result; serializeJson(value, result); return result; }
const std::string enabled = R"({"enabled":true,"timezone_minutes":480,"server":"ntp.example.test"})";
const std::string stored_enabled = R"({"schema_version":1,"enabled":true,"timezone_minutes":480,"server":"ntp.example.test"})";

class ClockHardware : public FakeHardware {
 public:
  bool available = true, load_ok = true, sync_ok = true;
  bool fail_save_once = false, fail_save_after_once = false, fail_all_saves = false;
  bool fail_apply_once = false, fail_all_apply = false;
  std::string stored;
  ai_maker::ClockSpec applied;
  ai_maker::ClockSnapshot clock;
  size_t clock_saves = 0, clock_applies = 0, services = 0, syncs = 0;
  std::vector<bool> connections;
  bool clockAvailable() const override { return available; }
  bool loadClock(std::string& value) override { value = stored; return load_ok; }
  bool saveClock(const std::string& value) override {
    ++clock_saves;
    if (fail_all_saves) return false;
    if (fail_save_once) { fail_save_once = false; return false; }
    stored = value;
    if (fail_save_after_once) { fail_save_after_once = false; return false; }
    return true;
  }
  bool applyClock(const ai_maker::ClockSpec& spec) override {
    ++clock_applies;
    if (fail_all_apply) return false;
    if (fail_apply_once) { fail_apply_once = false; applied = spec; return false; }
    applied = spec; clock.valid = false; clock.source = "none"; clock.epoch = 0; clock.local.clear();
    clock.sync_pending = spec.enabled; return true;
  }
  bool requestClockSync() override { ++syncs; return sync_ok; }
  void serviceClock(bool connected) override { ++services; connections.push_back(connected); clock.connected = connected; }
  ai_maker::ClockSnapshot clockStatus() const override { return clock; }
  void synchronized() { clock.valid = true; clock.source = "ntp"; clock.epoch = 1800000000; clock.local = "2027-01-15T16:00:00"; }
};

class Link {
 public:
  ai_maker::DeviceCore core;
  uint32_t now = 100;
  explicit Link(FakeHardware& hardware, bool open = true) : core(hardware) { core.begin(); if (open) ok("session.open"); }
  JsonDocument call(const std::string& op, const std::string& args = "{}", const std::string& session = "clock-tests") {
    JsonDocument request, body, reply;
    require(!deserializeJson(body, args), "valid test args");
    request["kind"] = "request"; request["protocol_version"] = 1; request["request_id"] = "clock-test";
    request["op"] = op;
    if (!session.empty()) request["session_id"] = session;
    std::string wire = json(request.as<JsonVariantConst>()); wire.pop_back(); wire += ",\"args\":" + args + "}";
    require(!deserializeJson(reply, core.process(wire, now)), "valid response"); return reply;
  }
  JsonDocument ok(const std::string& op, const std::string& args = "{}") {
    auto result = call(op, args);
    require(result["ok"].as<bool>(), op + ": " + result["code"].as<std::string>()); return result;
  }
  void error(const std::string& op, const std::string& args, const char* code, const std::string& session = "clock-tests") {
    auto result = call(op, args, session);
    require(!result["ok"].as<bool>() && result["code"] == code,
            op + " must fail with " + code + ", got " + result["code"].as<std::string>() + " for " + args);
  }
  void tick(uint32_t at) { now = at; core.tick(at); }
};

void capability_public_status_and_disabled_clock_do_not_invent_time() {
  ClockHardware hardware; Link link(hardware, false);
  require(link.ok("device.info")["data"]["capabilities"]["network_clock"] == true, "network clock capability");
  hardware.synchronized();
  auto result = link.ok("clock.status");
  require(result["data"]["enabled"] == false && result["data"]["valid"] == false &&
          result["data"]["source"] == "none" && result["data"]["epoch"] == 0 && result["data"]["local"] == "", "disabled clock suppresses stale HAL time");
  require(hardware.clock_saves == 0 && hardware.syncs == 0, "status never persists or queues synchronization");
  link.error("clock.configure", enabled, "SESSION_REQUIRED", "");
  link.error("clock.sync", "{}", "SESSION_REQUIRED", "");
  FakeHardware plain; Link unsupported(plain);
  require(unsupported.ok("device.info")["data"]["capabilities"]["network_clock"] == false, "plain hardware capability false");
  unsupported.error("clock.status", "{}", "UNSUPPORTED_CAPABILITY");
}

void strict_settings_and_owner_checks_precede_storage_or_apply() {
  ClockHardware hardware; Link link(hardware); const auto applies = hardware.clock_applies;
  for (const auto* args : {"{}", R"({"enabled":1,"timezone_minutes":480,"server":"ntp.test"})",
       R"({"enabled":true,"timezone_minutes":true,"server":"ntp.test"})",
       R"({"enabled":true,"timezone_minutes":480.0,"server":"ntp.test"})",
       R"({"enabled":true,"timezone_minutes":841,"server":"ntp.test"})",
       R"({"enabled":true,"timezone_minutes":-721,"server":"ntp.test"})",
       R"({"enabled":true,"timezone_minutes":480,"server":"https://ntp.test"})",
       R"({"enabled":true,"timezone_minutes":480,"server":"bad..name"})",
       R"({"enabled":true,"timezone_minutes":480,"server":"-bad.test"})",
       R"({"enabled":true,"timezone_minutes":480,"server":"bad-.test"})",
       R"({"enabled":true,"timezone_minutes":480,"server":"bad\u0000test"})",
       R"({"enabled":true,"timezone_minutes":480,"server":"ntp.test","epoch":1800000000})"})
    link.error("clock.configure", args, "INVALID_ARGUMENT");
  link.error("clock.configure", enabled, "SESSION_REQUIRED", "another-owner");
  link.error("clock.status", R"({"extra":1})", "INVALID_ARGUMENT");
  link.error("clock.sync", R"({"epoch":1800000000})", "INVALID_ARGUMENT");
  require(hardware.clock_saves == 0 && hardware.clock_applies == applies && hardware.syncs == 0, "invalid settings cannot write, apply, or accept PC epoch");
}

void persisted_settings_reboot_and_async_sync_preserve_runtime_budget() {
  ClockHardware hardware; Link link(hardware);
  auto configured = link.ok("clock.configure", enabled);
  require(configured["data"]["saved"] == true && configured["data"]["valid"] == false &&
          configured["data"]["sync_pending"] == true, "configure accepts settings without pretending SNTP has completed");
  require(hardware.applied.enabled && hardware.applied.timezone_minutes == 480 && hardware.applied.server == "ntp.example.test", "HAL receives board settings only");
  const auto saved = hardware.stored;
  const auto writes = hardware.clock_saves;
  link.ok("clock.sync"); require(hardware.syncs == 1 && hardware.clock_saves == writes, "sync queues work without another save");
  hardware.synchronized(); hardware.clock.uptime_ms = uint64_t{1} << 33;
  auto result = link.ok("clock.status");
  require(result["data"]["valid"] == true && result["data"]["source"] == "ntp" &&
          result["data"]["uptime_ms"].as<uint64_t>() == (uint64_t{1} << 33), "status preserves SNTP provenance and64-bit uptime");
  link.ok("session.close"); link.tick(60000);
  require(hardware.services > 0 && hardware.clock_saves == writes && hardware.stored == saved, "clock is serviced without a host and never writes every tick");
  ClockHardware reboot; reboot.stored = saved; Link cold(reboot, false);
  require(reboot.applied.enabled && cold.ok("clock.status")["data"]["saved"] == true &&
          cold.ok("clock.status")["data"]["valid"] == false, "reboot reloads settings but does not restore old synchronization provenance");
}

void invalid_or_unreadable_saved_record_stays_disabled_and_unmodified() {
  for (const auto& source : {stored_enabled + " trailing", stored_enabled + "{}", std::string("{bad}"),
       stored_enabled + std::string(1, '\0'), std::string(257, 'x'),
       std::string(R"({"schema_version":1,"enabled":true,"timezone_minutes":480,"server":"a..b"})")}) {
    ClockHardware hardware; hardware.stored = source; Link link(hardware, false);
    auto status = link.ok("clock.status");
    require(status["data"]["saved"] == false && status["data"]["enabled"] == false &&
            status["data"]["valid"] == false && status["data"]["error"] == "config_invalid", "bad record is reported, never partially accepted");
    require(hardware.stored == source && hardware.clock_saves == 0, "boot does not erase or normalize corrupt storage");
  }
  ClockHardware unavailable; unavailable.load_ok = false; Link blocked(unavailable, false);
  require(blocked.ok("clock.status")["data"]["error"] == "storage_error" && !unavailable.applied.enabled,
          "load failure cannot silently enable network clock");
}

void stale_or_invalid_hal_sources_are_never_reported_as_synchronized() {
  ClockHardware hardware; Link link(hardware); link.ok("clock.configure", enabled);
  for (const auto* source : {"none", "pc", "manual"}) {
    hardware.synchronized(); hardware.clock.source = source;
    require(link.ok("clock.status")["data"]["valid"] == false, "only SNTP provenance can make board time valid");
  }
  hardware.synchronized(); hardware.clock.epoch = 1699999999;
  require(link.ok("clock.status")["data"]["valid"] == false, "implausible old epoch rejected");
  hardware.synchronized(); hardware.clock.local = "2027-X1-15T16:00:00";
  require(link.ok("clock.status")["data"]["valid"] == false, "malformed same-length local time is rejected");
  hardware.synchronized();
  link.ok("clock.configure", R"({"enabled":false,"timezone_minutes":0,"server":"ntp.example.test"})");
  hardware.synchronized();
  require(link.ok("clock.status")["data"]["valid"] == false, "disable cannot continue exposing a previous synchronized value");
  link.error("clock.sync", "{}", "CLOCK_DISABLED");
}

void storage_failure_including_fail_after_does_not_commit_a_new_configuration() {
  for (bool after_commit : {false, true}) {
    ClockHardware hardware; Link link(hardware); link.ok("clock.configure", enabled);
    const auto previous = hardware.stored; const auto applies = hardware.clock_applies;
    hardware.fail_save_once = !after_commit; hardware.fail_save_after_once = after_commit;
    link.error("clock.configure", R"({"enabled":true,"timezone_minutes":0,"server":"new.example.test"})", "STORAGE_ERROR");
    auto status = link.ok("clock.status");
    require(hardware.stored == previous && hardware.clock_applies == applies &&
            status["data"]["server"] == "ntp.example.test" && status["data"]["error"] == "storage_error",
            "unconfirmed storage save restores prior record while keeping prior runtime settings");
  }
}

void apply_failure_restores_old_settings_or_exposes_failed_rollback() {
  ClockHardware hardware; Link link(hardware); link.ok("clock.configure", enabled);
  const auto previous = hardware.stored;
  hardware.fail_apply_once = true;
  link.error("clock.configure", R"({"enabled":false,"timezone_minutes":0,"server":"new.example.test"})", "HARDWARE_ERROR");
  require(hardware.stored == previous && hardware.applied.enabled && hardware.applied.server == "ntp.example.test" &&
          link.ok("clock.status")["data"]["error"] == "hardware_error", "apply failure restores storage and runtime");
  hardware.fail_all_apply = true;
  link.error("clock.configure", R"({"enabled":true,"timezone_minutes":60,"server":"other.example.test"})", "HARDWARE_ERROR");
  hardware.synchronized();
  auto uncertain = link.ok("clock.status");
  require(uncertain["data"]["error"] == "rollback_failed" && uncertain["data"]["valid"] == false,
          "unknown runtime after failed rollback is not advertised as valid old time");
  hardware.fail_all_apply = false; link.ok("clock.configure", enabled);
  hardware.fail_all_saves = true;
  link.error("clock.configure", R"({"enabled":false,"timezone_minutes":0,"server":"new.example.test"})", "STORAGE_ERROR");
  auto failed_storage = link.ok("clock.status");
  require(failed_storage["data"]["error"] == "rollback_failed" && failed_storage["data"]["saved"] == false,
          "failed storage rollback is not claimed durable");
}

void board_clock_requires_a_live_sntp_callback_and_formats_board_time() {
  clock_platform::reset(); ai_maker::BoardClock clock;
  ai_maker::ClockSpec spec; spec.enabled = true;
  require(clock.configure(spec) && !clock.snapshot().valid, "plausible preexisting wall time has no SNTP provenance");
  clock.service(false); require(clock_platform::dns_queries == 0, "offline clock does not resolve DNS");
  clock.service(true);
  require(clock_platform::requests.size() == 1 && clock_platform::starts == 0 && clock.snapshot().sync_pending,
          "service queues nonblocking DNS before numeric-only SNTP");
  clock_platform::completeDns(true);
  require(clock_platform::active && !clock.snapshot().valid, "starting SNTP is not synchronization proof");
  clock_platform::notify(1); require(!clock.snapshot().valid, "implausible SNTP timestamp rejected");
  clock_platform::notify(1800000000);
  auto status = clock.snapshot();
  require(status.valid && status.source == "ntp" && !status.sync_pending && status.local == "2027-01-15T16:00:00",
          "only real notification enables UTC epoch and configured offset display");
  clock_platform::millis = uint64_t{1} << 33;
  require(clock.snapshot().uptime_ms == (uint64_t{1} << 33), "HAL uptime does not wrap at32-bit millis");
}

void board_reconfigure_disable_and_late_dns_cannot_reuse_old_synchronization() {
  clock_platform::reset(); ai_maker::BoardClock clock;
  ai_maker::ClockSpec spec; spec.enabled = true;
  clock.configure(spec); clock.service(true); clock_platform::completeDns(true); clock_platform::notify(1800000000);
  auto old_notification = clock_platform::notification;
  spec.server = "new.example.test"; spec.timezone_minutes = 0;
  require(clock.configure(spec) && !clock.snapshot().valid && !clock_platform::active && clock_platform::notification == nullptr,
          "reconfigure invalidates old sync and unregisters callback before changing server");
  clock.service(true); require(clock_platform::requests.size() == 1, "new server resolution pending");
  spec.enabled = false; clock.configure(spec);
  clock_platform::completeDns(true);
  require(!clock_platform::active && !clock.snapshot().valid && !clock.snapshot().sync_pending,
          "late DNS after disable never starts SNTP");
  struct timeval old_time{}; old_time.tv_sec = 1800000000;
  old_notification(&old_time);
  require(!clock.snapshot().valid, "captured obsolete notification cannot reenable a disabled clock");
}

void board_disconnect_pending_dns_reconnect_and_holdover_are_safe() {
  clock_platform::reset(); ai_maker::BoardClock clock;
  ai_maker::ClockSpec spec; spec.enabled = true; clock.configure(spec); clock.service(true);
  clock.service(false); clock.service(true);
  require(clock_platform::requests.size() == 2, "reconnect starts a distinct DNS generation");
  clock_platform::completeDns(true, 0);
  require(clock_platform::starts == 0, "old connection DNS cannot use the new connection's SNTP PCB");
  clock_platform::completeDns(true); clock_platform::notify(1800000000);
  clock.service(false); clock_platform::current_epoch += 60;
  auto held = clock.snapshot();
  require(held.valid && held.source == "ntp" && !held.connected && held.epoch == 1800000060 && !clock_platform::active,
          "disconnection stops networking but retains previously synchronized system-clock holdover");
  require(clock.requestSync(), "offline explicit sync may be queued");
  const auto queries = clock_platform::dns_queries; clock.service(false);
  require(clock.snapshot().sync_pending && clock_platform::dns_queries == queries, "offline queued sync never blocks on DNS");
  clock.service(true); require(clock_platform::dns_queries == queries + 1, "queued synchronization resumes on reconnect");
}

void board_retry_limits_core_locking_and_invalid_config_preserve_invariants() {
  clock_platform::reset(); ai_maker::BoardClock clock;
  ai_maker::ClockSpec spec; spec.enabled = true; clock.configure(spec);
  clock_platform::netif_ok = false; clock.service(true);
  for (uint64_t at : {1ULL, 1000ULL, 59999ULL}) { clock_platform::millis = at; clock.service(true); }
  require(clock_platform::netif_calls == 1, "netif initialization failure is throttled instead of spinning every tick");
  clock_platform::netif_ok = true; clock_platform::millis = 60000; clock.service(true);
  require(clock_platform::dns_queries == 1, "failed first attempt is retried after60 seconds");
  clock_platform::completeDns(false); clock.service(true);
  require(clock_platform::dns_queries == 1, "failed DNS does not cause a tight retry loop");
  clock_platform::dns_result = ERR_OK; clock.requestSync(); clock.service(true); clock_platform::notify(1800000000);
  const auto locks = clock_platform::locks, starts = clock_platform::starts;
  clock_platform::locked = true; clock.requestSync(); clock.service(true); clock_platform::locked = false;
  require(clock_platform::locks == locks && clock_platform::starts == starts + 1, "calls already in TCPIP context do not recursively take its mutex");
  const auto saved = clock.snapshot(); auto invalid = spec; invalid.timezone_minutes = 841;
  require(!clock.configure(invalid) && clock.snapshot().valid == saved.valid && clock_platform::active,
          "invalid HAL configuration does not stop a healthy existing clock");
  invalid = spec; invalid.server = std::string("a\0b", 3);
  require(!clock.configure(invalid), "embedded NUL rejected at HAL boundary too");
}

void board_destroyed_owner_is_not_referenced_by_queued_dns() {
  clock_platform::reset();
  { ai_maker::BoardClock clock; ai_maker::ClockSpec spec; spec.enabled = true; clock.configure(spec); clock.service(true); }
  require(clock_platform::requests.size() == 1, "DNS context remains owned by lwIP until callback completion");
  clock_platform::completeDns(true);
  require(clock_platform::starts == 0 && !clock_platform::active, "generation rejects stale callback before dereferencing destroyed owner");
}
}  // namespace

int main() {
  const std::vector<std::pair<const char*, std::function<void()>>> tests = {
    {"capability_public_status_and_disabled_clock_do_not_invent_time", capability_public_status_and_disabled_clock_do_not_invent_time},
    {"strict_settings_and_owner_checks_precede_storage_or_apply", strict_settings_and_owner_checks_precede_storage_or_apply},
    {"persisted_settings_reboot_and_async_sync_preserve_runtime_budget", persisted_settings_reboot_and_async_sync_preserve_runtime_budget},
    {"invalid_or_unreadable_saved_record_stays_disabled_and_unmodified", invalid_or_unreadable_saved_record_stays_disabled_and_unmodified},
    {"stale_or_invalid_hal_sources_are_never_reported_as_synchronized", stale_or_invalid_hal_sources_are_never_reported_as_synchronized},
    {"storage_failure_including_fail_after_does_not_commit_a_new_configuration", storage_failure_including_fail_after_does_not_commit_a_new_configuration},
    {"apply_failure_restores_old_settings_or_exposes_failed_rollback", apply_failure_restores_old_settings_or_exposes_failed_rollback},
    {"board_clock_requires_a_live_sntp_callback_and_formats_board_time", board_clock_requires_a_live_sntp_callback_and_formats_board_time},
    {"board_reconfigure_disable_and_late_dns_cannot_reuse_old_synchronization", board_reconfigure_disable_and_late_dns_cannot_reuse_old_synchronization},
    {"board_disconnect_pending_dns_reconnect_and_holdover_are_safe", board_disconnect_pending_dns_reconnect_and_holdover_are_safe},
    {"board_retry_limits_core_locking_and_invalid_config_preserve_invariants", board_retry_limits_core_locking_and_invalid_config_preserve_invariants},
    {"board_destroyed_owner_is_not_referenced_by_queued_dns", board_destroyed_owner_is_not_referenced_by_queued_dns},
  };
  int failures = 0;
  for (const auto& test : tests) {
    try { test.second(); std::cout << "PASS " << test.first << '\n'; }
    catch (const std::exception& error) { ++failures; std::cout << "FAIL " << test.first << ": " << error.what() << '\n'; }
  }
  std::cout << tests.size() << " clock-core groups, " << failures << " failures\n";
  return failures ? 1 : 0;
}
