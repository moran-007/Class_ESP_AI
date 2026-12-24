#include "board_wireless.h"
#include "device_core.h"
#include "wireless_frame.h"
#include "wireless_events.h"
#include "wireless_presence.h"
#include "wireless_types.h"
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_mac.h>
#include <esp_now.h>
#include <esp_system.h>
#include <esp_wifi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <mbedtls/md.h>
#include <algorithm>
#include <cstring>
#include <limits>

namespace ai_maker {
namespace {
int hex(char c) { return c <= '9' ? c - '0' : c - 'a' + 10; }
bool expired(uint32_t deadline) { return static_cast<int32_t>(millis() - deadline) >= 0; }
std::string rejected(const std::string& input, const char* code, const char* message) {
  JsonDocument request, reply;
  deserializeJson(request, input);
  reply["kind"] = "response"; reply["protocol_version"] = 1;
  const auto identity = request["request_id"].as<JsonString>();
  reply["request_id"] = identity.size() && identity.size() <= 64 ? request["request_id"].as<std::string>() : "";
  reply["ok"] = false; reply["code"] = code; reply["message"] = message;
  std::string output; serializeJson(reply, output); return output;
}
bool allowedRequest(const std::string& input, std::string& operation) {
  JsonDocument document;
  if (input.empty() || input.size() > kWirelessMaxBytes ||
      deserializeJson(document, input, DeserializationOption::NestingLimit(24)) ||
      !document["op"].is<const char*>()) return false;
  operation = document["op"].as<std::string>();
  return wirelessAllowedOperation(operation) &&
         !wirelessRequestsLocalIoExtension(operation, document["args"].as<JsonObjectConst>());
}
}

struct BoardWireless::Impl {
  struct Datagram { uint16_t bytes = 0; uint8_t data[kWirelessLanDatagramBytes]{}; };
  // Keep the ESP-NOW callback queue at its existing 250-byte packet budget.
  struct RadioDatagram { uint16_t bytes = 0; uint8_t data[kWirelessDatagramBytes]{}; };
  static Impl* callback_owner;
  WirelessProfile profile;
  bool configured = false, ready = false, esp_initialized = false, esp_ready = false, udp_bound = false, sending = false, tx_fault = false;
  bool tx_busy = false, has_traffic = false;
  std::string error, presence_error, event_error;
  uint8_t mac[6]{}, peer_mac[6]{}, key[16]{};
  uint64_t nonce = 0, tx_peer_nonce = 0, request_peer_nonce = 0;
  uint32_t sequence = 0, waiting_sequence = 0;
  uint32_t exchange_deadline = 0, traffic_since = 0, event_sequence = 0, last_probe_sequence = 0;
  bool hello_received = false, connected_event_pending = false;
  std::string response, cached_request, cached_response;
  WirelessReassembler response_assembler, request_assembler;
  WirelessReplayWindow request_replay;
  WirelessEvents events;
  WirePeerEpoch peer_epoch;
  WirelessPresence presence;
  WiFiUDP udp;
  IPAddress peer_ip, bound_ip;
  QueueHandle_t rx = nullptr, tx = nullptr;

  Impl() {
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
  }
  bool active() const {
    return configured && profile.role_configured && profile.role != "off" && profile.mode != "off";
  }
  void ensureNonce() {
    if (nonce) return;
    // Obtain the epoch only after the Wi-Fi radio is running, when ESP32's
    // hardware RNG has the RF entropy source enabled.
    nonce = (static_cast<uint64_t>(esp_random()) << 32) | esp_random();
    if (!nonce) nonce = 1;
    presence.reset(nonce);
  }
  void setReady(bool value) { ready = value; presence.setReady(value, millis()); }
  void noteTraffic() { has_traffic = true; traffic_since = millis(); }
  bool traffic(uint32_t now_ms) const {
    return ready && presence.connected(now_ms) && has_traffic &&
           static_cast<uint32_t>(now_ms - traffic_since) < kWirelessTrafficMs;
  }
  ~Impl() {
    if (esp_initialized) {
      esp_now_unregister_recv_cb(); esp_now_unregister_send_cb(); esp_now_deinit();
    }
    if (callback_owner == this) callback_owner = nullptr;
    udp.stop();
    if (rx) vQueueDelete(rx);
    if (tx) vQueueDelete(tx);
  }
  static void received(const esp_now_recv_info_t* info, const uint8_t* data, int bytes) {
    Impl* owner = callback_owner;
    if (!owner || !owner->rx || !info || !info->src_addr || !data ||
        bytes < static_cast<int>(kWirelessHeaderBytes + kWirelessTagBytes) || bytes > static_cast<int>(kWirelessDatagramBytes) ||
        std::memcmp(info->src_addr, owner->peer_mac, 6)) return;
    RadioDatagram packet;
    packet.bytes = static_cast<uint16_t>(bytes);
    std::memcpy(packet.data, data, static_cast<size_t>(bytes));
    xQueueSend(owner->rx, &packet, 0);  // Wi-Fi task: bounded copy only, never Core/GPIO/JSON.
  }
  static void sent(const esp_now_send_info_t*, esp_now_send_status_t status) {
    Impl* owner = callback_owner;
    if (!owner || !owner->tx) return;
    const bool success = status == ESP_NOW_SEND_SUCCESS;
    xQueueSend(owner->tx, &success, 0);
  }
  bool authenticate(const uint8_t* data, size_t bytes, uint8_t* result) const {
    const auto* algorithm = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    uint8_t digest[32]{};
    if (!algorithm || mbedtls_md_hmac(algorithm, key, sizeof(key), data, bytes, digest)) return false;
    std::memcpy(result, digest, kWirelessTagBytes);
    return true;
  }
  bool verify(const Datagram& packet) const {
    const size_t limit = profile.mode == "lan" ? kWirelessLanDatagramBytes : kWirelessDatagramBytes;
    if (packet.bytes < kWirelessHeaderBytes + kWirelessTagBytes || packet.bytes > limit) return false;
    const size_t signed_bytes = packet.bytes - kWirelessTagBytes;
    uint8_t tag[kWirelessTagBytes]{};
    if (!authenticate(packet.data, signed_bytes, tag)) return false;
    uint8_t difference = 0;
    for (size_t i = 0; i < kWirelessTagBytes; ++i) difference |= tag[i] ^ packet.data[signed_bytes + i];
    return difference == 0;
  }
  void refresh() {
    if (!active()) { setReady(false); return; }
    if (profile.mode == "espnow") {
      const bool usable = esp_ready && !tx_fault;
      if (usable) ensureNonce();
      setReady(usable); return;
    }
    const bool connected = WiFi.STA.hasIP();
    const IPAddress current = connected ? WiFi.localIP() : IPAddress();
    if (udp_bound && (!connected || bound_ip != current)) {
      udp.stop(); udp_bound = false; setReady(false);
    }
    if (!connected) { setReady(false); error = "wifi_not_connected"; return; }
    if (!udp_bound) {
      // Avoid modem-sleep bursts at DTIM boundaries on the control link.
      if (esp_wifi_set_ps(WIFI_PS_NONE) != ESP_OK) {
        setReady(false); error = "wifi_power_mode_failed"; return;
      }
      udp_bound = udp.begin(static_cast<uint16_t>(profile.port)) == 1;
      bound_ip = current;
      error = udp_bound ? "" : "udp_bind_failed";
    }
    if (udp_bound) ensureNonce();
    setReady(udp_bound);
  }
  void start(const WirelessProfile& next) {
    profile = next;
    configured = !profile.peer.empty() && !profile.key.empty();
    if (!active()) return;
    for (size_t i = 0; i < sizeof(key); ++i) key[i] = static_cast<uint8_t>((hex(profile.key[2 * i]) << 4) | hex(profile.key[2 * i + 1]));
    if (profile.mode == "lan") { peer_ip.fromString(profile.peer.c_str()); refresh(); return; }
    for (size_t i = 0; i < 6; ++i) peer_mac[i] = static_cast<uint8_t>((hex(profile.peer[i * 3]) << 4) | hex(profile.peer[i * 3 + 1]));
    rx = xQueueCreate(32, sizeof(RadioDatagram)); tx = xQueueCreate(1, sizeof(bool));
    if (!rx || !tx) { error = "queue_allocation_failed"; return; }
    WiFi.persistent(false); WiFi.setAutoReconnect(false);
    if (!WiFi.mode(WIFI_STA)) { error = "espnow_start_failed"; return; }
    const auto disconnected = esp_wifi_disconnect();
    if ((disconnected != ESP_OK && disconnected != ESP_ERR_WIFI_NOT_CONNECT) ||
        esp_wifi_set_channel(static_cast<uint8_t>(profile.channel), WIFI_SECOND_CHAN_NONE) != ESP_OK ||
        esp_wifi_set_ps(WIFI_PS_NONE) != ESP_OK || esp_now_init() != ESP_OK) {
      error = "espnow_start_failed"; return;
    }
    esp_initialized = true;
    callback_owner = this;
    esp_now_peer_info_t peer{};
    std::memcpy(peer.peer_addr, peer_mac, 6); std::memcpy(peer.lmk, key, 16);
    peer.channel = static_cast<uint8_t>(profile.channel); peer.ifidx = WIFI_IF_STA; peer.encrypt = true;
    // A project-specific PMK is derived from the pairing key; no default PMK.
    uint8_t pmk[16]{};
    static const uint8_t domain[] = "ai-maker-espnow-pmk-v1";
    if (!authenticate(domain, sizeof(domain) - 1, pmk) || esp_now_set_pmk(pmk) != ESP_OK ||
        esp_now_add_peer(&peer) != ESP_OK || esp_now_register_recv_cb(received) != ESP_OK ||
        esp_now_register_send_cb(sent) != ESP_OK) { error = "espnow_peer_failed"; return; }
    esp_ready = true; ensureNonce(); setReady(true); error.clear();
  }
  bool transmit(WirelessFrameType type, uint64_t target, uint32_t seq, const std::string& text, uint32_t deadline) {
    const bool presence_frame = type == WirelessFrameType::Probe || type == WirelessFrameType::ProbeAck;
    std::string& send_error = presence_frame ? presence_error : type == WirelessFrameType::Event ? event_error : error;
    if (tx_busy) { send_error = "transmit_busy"; return false; }
    tx_busy = true;
    struct TxGuard { bool& busy; ~TxGuard() { busy = false; } } guard{tx_busy};
    std::vector<WirelessDatagram> packets;
    const size_t payload_bytes = profile.mode == "lan" ? kWirelessLanPayloadBytes : kWirelessPayloadBytes;
    if (!ready) { send_error = "wireless_not_ready"; return false; }
    if (!encodeWirelessMessage(type, nonce, target, seq, text, packets, send_error, payload_bytes)) return false;
    for (auto& bytes : packets) {
      if (expired(deadline)) { send_error = "send_deadline"; return false; }
      uint8_t tag[kWirelessTagBytes]{};
      if (!authenticate(bytes.data(), bytes.size(), tag)) { send_error = "authentication_unavailable"; return false; }
      bytes.insert(bytes.end(), tag, tag + sizeof(tag));
      if (profile.mode == "espnow") {
        if (tx_fault || esp_now_send(peer_mac, bytes.data(), bytes.size()) != ESP_OK) { send_error = "espnow_send_failed"; return false; }
        bool success = false;
        if (expired(deadline)) { tx_fault = true; setReady(false); send_error = "send_deadline"; return false; }
        const uint32_t remaining = static_cast<uint32_t>(deadline - millis());
        const uint32_t wait_ms = std::min<uint32_t>(50, remaining);
        if (!xQueueReceive(tx, &success, pdMS_TO_TICKS(std::max<uint32_t>(1, wait_ms)))) {
          // An uncorrelated late send callback must never acknowledge a later fragment.
          tx_fault = true; setReady(false); send_error = "espnow_send_callback_timeout"; return false;
        }
        if (!success) { send_error = "espnow_delivery_failed"; return false; }
      } else {
        if (!udp.beginPacket(peer_ip, static_cast<uint16_t>(profile.port)) ||
            udp.write(bytes.data(), bytes.size()) != bytes.size() || !udp.endPacket()) {
          send_error = "udp_send_failed"; return false;
        }
        delay(4);  // At most three LAN v2 fragments; no action retry.
      }
    }
    if (type == WirelessFrameType::Request || type == WirelessFrameType::Response || type == WirelessFrameType::Event) noteTraffic();
    return true;
  }
  bool transmitPresence(WirelessFrameType type, uint64_t target, uint32_t seq) {
    const uint32_t now_ms = millis();
    uint32_t deadline = now_ms + 50;
    if (sending) {
      if (expired(exchange_deadline)) return false;
      if (static_cast<uint32_t>(exchange_deadline - now_ms) < 50) deadline = exchange_deadline;
    }
    return transmit(type, target, seq, "", deadline);
  }
  uint32_t applicationDeadline(uint32_t duration) const {
    const uint32_t now_ms = millis();
    if (sending && (expired(exchange_deadline) || static_cast<uint32_t>(exchange_deadline - now_ms) < duration))
      return exchange_deadline;
    return now_ms + duration;
  }
  bool publish(const std::string& name, const std::string& data, uint32_t& seq, std::string& result_error) {
    seq = 0;
    std::string envelope;
    if (!WirelessEvents::encode(name, data, envelope, result_error)) return false;
    if (!ready || !presence.connected(millis()) || !peer_epoch.nonce()) { result_error = "WIRELESS_NOT_READY"; return false; }
    if (event_sequence == std::numeric_limits<uint32_t>::max()) { result_error = "event_sequence_exhausted"; return false; }
    const uint32_t next = ++event_sequence;  // Every attempt consumes its sequence; no retry or application acknowledgement.
    if (!transmit(WirelessFrameType::Event, peer_epoch.nonce(), next, envelope, applicationDeadline(250))) {
      result_error = event_error; return false;
    }
    seq = next; result_error.clear(); return true;
  }
  void publishConnected() {
    if (!connected_event_pending || !presence.connected(millis()) || tx_busy) return;
    connected_event_pending = false;
    JsonDocument data; data["role"] = profile.role;
    std::string body; serializeJson(data, body);
    uint32_t seq = 0;
    publish("link.connected", body, seq, event_error);
  }
  void probe() {
    const uint32_t now_ms = millis();
    presence.setReady(ready, now_ms);
    if (!ready) return;
    uint32_t health_sequence = 0;
    if (presence.nextProbe(now_ms, health_sequence)) {
      last_probe_sequence = health_sequence;
      if (transmitPresence(WirelessFrameType::Probe, 0, health_sequence)) presence_error.clear();
    } else if (presence.exhausted()) presence_error = "presence_sequence_exhausted";
  }
  bool receive(Datagram& packet) {
    if (profile.mode == "espnow") {
      RadioDatagram radio;
      if (!rx || !xQueueReceive(rx, &radio, 0)) return false;
      packet.bytes = radio.bytes;
      std::memcpy(packet.data, radio.data, radio.bytes);
      return true;
    }
    const int bytes = udp.parsePacket();
    if (bytes <= 0) return false;
    if (bytes < static_cast<int>(kWirelessHeaderBytes + kWirelessTagBytes) || bytes > static_cast<int>(kWirelessLanDatagramBytes) ||
        udp.remoteIP() != peer_ip || udp.remotePort() != static_cast<uint16_t>(profile.port)) {
      udp.flush(); packet.bytes = 0; return true;
    }
    const int received_bytes = udp.read(packet.data, sizeof(packet.data));
    packet.bytes = received_bytes == bytes ? static_cast<uint16_t>(bytes) : 0;
    return true;
  }
  void poll(DeviceCore* core) {
    refresh();
    if (!ready) return;
    Datagram packet;
    size_t budget = 32;
    const uint32_t poll_deadline = millis() + 10;
    while (budget-- && !expired(poll_deadline) && receive(packet)) {
      if (core) core->tick(millis());
      if (!verify(packet)) continue;
      WirelessFrame frame;
      const size_t payload_bytes = profile.mode == "lan" ? kWirelessLanPayloadBytes : kWirelessPayloadBytes;
      std::string decode_error;
      if (!decodeWirelessFrame(packet.data, packet.bytes - kWirelessTagBytes, frame, decode_error, payload_bytes)) {
        const auto type = static_cast<WirelessFrameType>(packet.data[5]);
        if (type == WirelessFrameType::Probe || type == WirelessFrameType::ProbeAck) presence_error = decode_error;
        else if (type == WirelessFrameType::Event) event_error = decode_error;
        else error = decode_error;
        continue;
      }
      // Health control never selects an application peer, advances an action
      // sequence, touches its reassembler/replay/cache, or counts as traffic.
      if (frame.type == WirelessFrameType::Probe) {
        transmitPresence(WirelessFrameType::ProbeAck, frame.nonce, frame.sequence);
        continue;
      }
      if (frame.type == WirelessFrameType::ProbeAck) {
        const bool connected = presence.connected(millis());
        if (presence.acceptAck(frame.nonce, frame.target_nonce, frame.sequence, millis())) {
          const uint64_t previous_nonce = peer_epoch.nonce();
          presence_error.clear();
          const bool epoch_confirmed = peer_epoch.confirmProbe(frame.nonce, frame.sequence);
          if (epoch_confirmed && (!connected || previous_nonce != peer_epoch.nonce())) connected_event_pending = true;
        }
        continue;
      }
      if (frame.type == WirelessFrameType::Event) {
        if (events.accept(frame, nonce, millis(), event_error)) noteTraffic();
        continue;
      }
      // Both runtime roles answer greetings, including while waiting for an
      // outgoing RPC. Greetings never select or reset an incoming RPC epoch.
      if (frame.type == WirelessFrameType::Hello) {
        if (frame.crc == wirelessCrc32(""))
          transmit(WirelessFrameType::HelloAck, frame.nonce, frame.sequence, "", applicationDeadline(250));
        continue;
      }
      if (frame.type == WirelessFrameType::HelloAck) {
        if (sending && !hello_received && frame.target_nonce == nonce && frame.sequence == waiting_sequence && frame.crc == wirelessCrc32("")) {
          tx_peer_nonce = frame.nonce; hello_received = true;
          // Fence probes allocated before this authenticated epoch proof, so a
          // delayed old-boot ProbeAck cannot roll event addressing back.
          const uint64_t previous_nonce = peer_epoch.nonce();
          peer_epoch.confirmHandshake(frame.nonce, last_probe_sequence);
          // A newly confirmed peer boot is a new connection even while the
          // previous boot's presence lease is still alive. Publish after poll.
          if (previous_nonce != peer_epoch.nonce()) connected_event_pending = true;
        }
        continue;
      }
      if (frame.type == WirelessFrameType::Response) {
        if (!sending || frame.target_nonce != nonce || frame.sequence != waiting_sequence || !hello_received || frame.nonce != tx_peer_nonce) continue;
        std::string assembled;
        if (response_assembler.accept(frame, millis(), assembled, error) == WirelessAssemblyResult::Complete) {
          response = std::move(assembled); noteTraffic();
        }
        continue;
      }
      if (frame.type != WirelessFrameType::Request || frame.target_nonce != nonce || !core) continue;
      if (!request_replay.selectRequestPeer(frame, nonce)) { error = "retired_peer_or_boot_limit"; continue; }
      if (request_peer_nonce != frame.nonce) {
        request_peer_nonce = frame.nonce; request_assembler.reset(); cached_request.clear(); cached_response.clear();
      }
      if (request_replay.inspect(frame.nonce, frame.sequence) == WirelessReplayResult::Stale) continue;
      std::string request;
      if (request_assembler.accept(frame, millis(), request, error) != WirelessAssemblyResult::Complete) continue;
      noteTraffic();
      if (request_replay.inspect(frame.nonce, frame.sequence) == WirelessReplayResult::Duplicate) {
        if (request == cached_request) transmit(WirelessFrameType::Response, frame.nonce, frame.sequence, cached_response, applicationDeadline(1000));
        continue;
      }
      request_replay.commit(frame.sequence);  // Commit before execution, including rejected commands.
      cached_request = request;
      std::string operation;
      if (!allowedRequest(request, operation)) {
        cached_response = rejected(request, "UNSUPPORTED_OPERATION", "Wireless supports LED, GPIO/ADC/PWM, sessions and runtime screen/page commands only");
      } else if (operation == "adc.read") {
        JsonDocument document; deserializeJson(document, request);
        const auto pin = document["args"]["pin"];
        if (!pin.is<int>() || pin.is<bool>() || pin.as<int>() < 1 || pin.as<int>() > 10)
          cached_response = rejected(request, "UNSUPPORTED_CAPABILITY", "Wireless ADC uses ADC1 GPIO1..10 only; reserved GPIO remains unavailable");
        else cached_response = core->process(request, millis());
      } else cached_response = core->process(request, millis());
      if (cached_response.size() > kWirelessMaxBytes)
        cached_response = rejected(request, "RESPONSE_TOO_LARGE", "Wireless reply exceeds 4096 bytes; request a smaller pins.list page");
      transmit(WirelessFrameType::Response, frame.nonce, frame.sequence, cached_response, applicationDeadline(1000));
    }
    probe();
    publishConnected();
  }
};
BoardWireless::Impl* BoardWireless::Impl::callback_owner = nullptr;
BoardWireless::BoardWireless() = default;
BoardWireless::~BoardWireless() { delete impl_; }
void BoardWireless::begin(const std::string& stored) {
  std::string error;
  if (!apply(stored, error) && !impl_) { impl_ = new Impl(); impl_->error = "invalid_saved_profile"; }
}
bool BoardWireless::apply(const std::string& stored, std::string& error) {
  WirelessProfile profile;
  if (!stored.empty()) {
    JsonDocument document;
    if (stored.size() > 512 || deserializeJson(document, stored) ||
        !parseWirelessProfile(document.as<JsonObjectConst>(), profile, error)) {
      if (error.empty()) error = "invalid_saved_profile";
      return false;
    }
  }
  if (impl_ && (impl_->sending || impl_->tx_busy)) { error = "WIRELESS_BUSY"; return false; }
  const bool previous_espnow = usesEspNow();
  delete impl_; impl_ = new Impl();
  impl_->start(profile);
  if (previous_espnow && !usesEspNow()) {
    // ESP-NOW temporarily disconnected the router without erasing its saved
    // Wi-Fi credentials. Returning to off/LAN restores the usual Wi-Fi path.
    WiFi.setAutoReconnect(true);
    WiFi.reconnect();
  }
  if (impl_->active() && impl_->profile.mode == "espnow" && !impl_->esp_ready) {
    error = impl_->error.empty() ? "espnow_start_failed" : impl_->error;
    return false;
  }
  error.clear(); return true;
}
void BoardWireless::service(DeviceCore& core) {
  core_ = &core;
  if (impl_) impl_->poll(&core);
  const uint32_t now_ms = millis();
  core.updateWirelessIndicator(impl_ && impl_->ready && impl_->presence.connected(now_ms),
                               impl_ && impl_->traffic(now_ms), now_ms);
}
bool BoardWireless::usesEspNow() const { return impl_ && impl_->active() && impl_->profile.mode == "espnow"; }
bool BoardWireless::requiresAwakeRadio() const { return impl_ && impl_->active(); }
std::string BoardWireless::status() const {
  JsonDocument document;
  document["role"] = impl_ ? impl_->profile.role : "off";
  document["role_configured"] = impl_ && impl_->profile.role_configured;
  document["mode"] = impl_ ? impl_->profile.mode : "off";
  document["configured"] = impl_ && impl_->configured;
  document["ready"] = impl_ && impl_->ready;
  const uint32_t now_ms = millis();
  document["peer_connected"] = impl_ && impl_->ready && impl_->presence.connected(now_ms);
  uint32_t age_ms = 0;
  // Age since the latest matching authenticated ProbeAck; null before any Ack.
  if (impl_ && impl_->presence.lastSeenAge(now_ms, age_ms)) document["peer_last_seen_ms"] = age_ms;
  else document["peer_last_seen_ms"] = nullptr;
  document["traffic"] = impl_ && impl_->traffic(now_ms);
  document["presence_error"] = impl_ ? impl_->presence_error : "";
  document["events_pending"] = impl_ ? impl_->events.pending() : 0;
  document["events_dropped"] = impl_ ? impl_->events.dropped() : 0;
  document["event_error"] = impl_ ? impl_->event_error : "";
  char mac[18]{};
  uint8_t address[6]{};
  if (impl_) std::memcpy(address, impl_->mac, sizeof(address)); else esp_read_mac(address, ESP_MAC_WIFI_STA);
  snprintf(mac, sizeof(mac), "%02x:%02x:%02x:%02x:%02x:%02x", address[0], address[1], address[2], address[3], address[4], address[5]);
  document["mac"] = mac;
  document["peer"] = impl_ && impl_->configured ? impl_->profile.peer : "";
  document["channel"] = impl_ ? impl_->profile.channel : 6;
  document["port"] = impl_ ? impl_->profile.port : 8765;
  document["ip"] = impl_ && impl_->configured && impl_->profile.mode == "lan" && WiFi.STA.hasIP() ? WiFi.localIP().toString().c_str() : "";
  document["error"] = impl_ ? impl_->error : "";
  document["physical_verified"] = false;
  std::string output; serializeJson(document, output); return output;
}
bool BoardWireless::exchange(const std::string& request, std::string& response, std::string& error) {
  response.clear();
  if (!impl_ || !impl_->active()) { error = "WIRELESS_NOT_READY"; return false; }
  auto& link = *impl_;
  link.refresh();
  if (!link.ready || link.sending || link.sequence == std::numeric_limits<uint32_t>::max()) { error = "WIRELESS_NOT_READY"; return false; }
  std::string operation;
  if (!allowedRequest(request, operation)) { error = "UNSUPPORTED_OPERATION"; return false; }
  // ST7735 cold init includes >=1160 ms of library reset/sleep-out waits.
  // Closing a session may also initialize its saved default page. Keep these
  // bounded below the SDK's default 2 s USB timeout without retrying actions.
  const bool initializes_display = operation == "pages.show" || operation == "pages.text" ||
                                   operation == "display.begin" || operation == "session.close";
  const uint32_t deadline = millis() + (initializes_display ? 1800 : 1000);
  link.exchange_deadline = deadline;
  link.sending = true; link.hello_received = false; link.tx_peer_nonce = 0; link.response.clear(); link.response_assembler.reset();
  link.waiting_sequence = ++link.sequence;
  const auto finish = [&](const char* code) {
    link.sending = false; link.waiting_sequence = 0; link.exchange_deadline = 0;
    if (code) { error = code; return false; }
    response = link.response; error.clear(); return true;
  };
  if (!link.transmit(WirelessFrameType::Hello, 0, link.waiting_sequence, "", deadline)) return finish("WIRELESS_SEND_FAILED");
  while (!expired(deadline) && !link.hello_received) { link.poll(core_); delay(1); }
  if (!link.hello_received) return finish("WIRELESS_TIMEOUT");
  if (!link.transmit(WirelessFrameType::Request, link.tx_peer_nonce, link.waiting_sequence, request, deadline)) return finish("WIRELESS_SEND_FAILED");
  while (!expired(deadline) && link.response.empty()) { link.poll(core_); delay(1); }
  if (link.response.empty()) return finish("WIRELESS_TIMEOUT");
  return finish(nullptr);
}
bool BoardWireless::publishEvent(const std::string& name, const std::string& data, uint32_t& sequence, std::string& error) {
  sequence = 0;
  if (!impl_ || !impl_->active()) { error = "WIRELESS_NOT_READY"; return false; }
  impl_->refresh();
  if (impl_->publish(name, data, sequence, error)) return true;
  if (error != "WIRELESS_NOT_READY") error = "WIRELESS_SEND_FAILED";
  return false;
}
std::string BoardWireless::readEvents(int limit) {
  if (limit < 1 || limit > 4) return "";
  if (impl_) return impl_->events.read(impl_->profile.peer, limit);
  return "{\"events\":[],\"dropped\":0,\"physical_verified\":false}";
}
}  // namespace ai_maker
