#include "board_clock.h"
#ifndef AI_MAKER_CLOCK_TEST_PLATFORM
#include <esp_netif.h>
#include <esp_timer.h>
#include <lwip/dns.h>
#include <lwip/apps/sntp.h>
#include <lwip/tcpip.h>
#endif
#include <cstring>
#include <ctime>
#include <new>
#include <sys/time.h>

// This notification API is declared in ESP-IDF's esp_sntp.h. Include only its
// declaration here: that header also defines deprecated wrappers named like
// the raw lwIP calls, which this driver already serializes with its core lock.
extern "C" void sntp_set_time_sync_notification_cb(void (*callback)(struct timeval*));

namespace ai_maker {
namespace {
constexpr int64_t kMinimumEpoch = 1700000000;
constexpr uint64_t kRetryMs = 60000;

class TcpipLock {
 public:
  TcpipLock() : acquired_(!sys_thread_tcpip(LWIP_CORE_LOCK_QUERY_HOLDER)) {
    if (acquired_) LOCK_TCPIP_CORE();
  }
  ~TcpipLock() { if (acquired_) UNLOCK_TCPIP_CORE(); }
 private:
  bool acquired_;
};

uint64_t uptime() { return static_cast<uint64_t>(esp_timer_get_time()) / 1000; }
int64_t epoch() {
#ifdef AI_MAKER_CLOCK_TEST_PLATFORM
  return boardClockTestEpoch();
#else
  return static_cast<int64_t>(time(nullptr));
#endif
}
}

std::atomic<bool> BoardClock::synchronized_{false};
std::atomic<bool> BoardClock::pending_{false};
std::atomic<bool> BoardClock::accepting_{false};
std::atomic<uint32_t> BoardClock::generation_{0};

BoardClock::~BoardClock() { stop(); }

void BoardClock::stop() {
  if (netif_ready_) {
    TcpipLock lock;
    // DNS owns its callback context until completion. Invalidate that context
    // before removing the SNTP PCB; its late reply must never restart SNTP.
    ++generation_;
    accepting_.store(false);
    sntp_set_time_sync_notification_cb(nullptr);
    if (running_.load()) sntp_stop();
    running_.store(false); resolving_.store(false);
  } else {
    ++generation_; accepting_.store(false);
  }
}

bool BoardClock::configure(const ClockSpec& spec) {
  if (spec.timezone_minutes < -720 || spec.timezone_minutes > 840 ||
      spec.server.empty() || spec.server.size() >= server_.size() || spec.server.find('\0') != std::string::npos) return false;
  stop();
  spec_ = spec;
  std::memcpy(server_.data(), spec.server.c_str(), spec.server.size() + 1);
  requested_ = spec.enabled;
  synchronized_.store(false);
  pending_.store(spec.enabled);
  return true;
}

bool BoardClock::requestSync() {
  if (!spec_.enabled) return false;
  requested_ = true;
  pending_.store(true);
  return true;
}

void BoardClock::start() {
  requested_ = false; last_attempt_ms_ = uptime(); pending_.store(true);
  if (esp_netif_init() != ESP_OK) return;
  netif_ready_ = true;
  TcpipLock lock;
  accepting_.store(false); sntp_set_time_sync_notification_cb(nullptr);
  if (running_.load()) sntp_stop();
  running_.store(false); resolving_.store(false);
  const uint32_t generation = ++generation_;
  struct DnsRequest { BoardClock* owner; uint32_t generation; };
  auto* request = new (std::nothrow) DnsRequest{this, generation};
  if (!request) return;
  resolving_.store(true);
  const auto resolved = [](const char*, const ip_addr_t* address, void* context) {
    auto* request = static_cast<DnsRequest*>(context);
    const auto generation = request->generation;
    BoardClock* owner = request->owner;
    delete request;
    // A stale context is rejected before dereferencing its owner, including
    // when a native test has already destroyed that BoardClock instance.
    if (generation != generation_.load()) return;
    owner->resolving_.store(false);
    if (!address || !owner->spec_.enabled || !owner->connected_.load()) return;
    // Resolve DNS ourselves: lwIP SNTP's built-in DNS completion can outlive
    // sntp_stop(). Numeric-only SNTP has no such stale DNS/removed-PCB path.
    for (uint8_t index = 0; index < SNTP_MAX_SERVERS; ++index) {
      sntp_setservername(index, nullptr);
      sntp_setserver(index, nullptr);
    }
    sntp_set_time_sync_notification_cb([](struct timeval* received) {
      if (accepting_.load() && received && received->tv_sec >= kMinimumEpoch) {
        synchronized_.store(true); pending_.store(false);
      }
    });
    sntp_setoperatingmode(SNTP_OPMODE_POLL);
    sntp_setserver(0, address);
    accepting_.store(true); pending_.store(true);
    sntp_init();
    owner->running_.store(sntp_enabled() != 0);
    if (!owner->running_.load()) accepting_.store(false);
  };
  ip_addr_t address{};
  const auto result = dns_gethostbyname(server_.data(), &address, resolved, request);
  if (result == ERR_OK) resolved(server_.data(), &address, request);
  else if (result != ERR_INPROGRESS) resolved(server_.data(), nullptr, request);
}

void BoardClock::service(bool connected) {
  const bool reconnected = connected && !connected_.load();
  connected_.store(connected);
  if (!spec_.enabled || !connected) {
    if (running_.load() || resolving_.load()) stop();
    pending_.store(spec_.enabled && requested_);
    return;
  }
  if (reconnected || requested_ ||
      ((!running_.load() || !synchronized_.load()) && uptime() - last_attempt_ms_ >= kRetryMs)) start();
}

ClockSnapshot BoardClock::snapshot() const {
  ClockSnapshot value;
  value.connected = connected_.load();
  value.sync_pending = pending_.load();
  value.uptime_ms = uptime();
  const auto current = epoch();
  if (!spec_.enabled || !synchronized_.load() || current < kMinimumEpoch) return value;
  value.valid = true;
  value.source = "ntp";
  value.epoch = current;
  const time_t shifted = static_cast<time_t>(current + static_cast<int64_t>(spec_.timezone_minutes) * 60);
  struct tm local{};
  char formatted[24]{};
  if (!gmtime_r(&shifted, &local) || !strftime(formatted, sizeof(formatted), "%Y-%m-%dT%H:%M:%S", &local)) {
    value.valid = false; value.source = "none"; value.epoch = 0; return value;
  }
  value.local = formatted;
  return value;
}

}  // namespace ai_maker
