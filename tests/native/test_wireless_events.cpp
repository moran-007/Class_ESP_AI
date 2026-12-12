#include "wireless_events.h"
#include "wireless_types.h"
#include <ArduinoJson.h>
#include <iostream>
#include <stdexcept>

namespace {
void check(bool good, const char* message) { if (!good) throw std::runtime_error(message); }
std::vector<ai_maker::WirelessFrame> frames(ai_maker::WirelessFrameType type, uint64_t source, uint64_t target,
                                          uint32_t sequence, const std::string& text) {
  using namespace ai_maker;
  std::string error;
  std::vector<WirelessDatagram> packets;
  check(encodeWirelessMessage(type, source, target, sequence, text, packets, error), "test message encodes");
  std::vector<WirelessFrame> output;
  for (const auto& packet : packets) {
    WirelessFrame frame;
    check(decodeWirelessFrame(packet.data(), packet.size(), frame, error), "test frame decodes");
    output.push_back(frame);
  }
  return output;
}
}

int main() {
  using namespace ai_maker;
  std::string error, envelope, complete;
  check(WirelessEvents::encode("sensor.changed", R"({ "value": 3 })", envelope, error) &&
        envelope == R"({"name":"sensor.changed","data":{"value":3}})", "event envelope uses validated object data");
  for (const auto* name : {"", "0bad", "a b", "a/b", "\xc3\xa9", "abcdefghijklmnopqrstuvwxyz1234567"})
    check(!WirelessEvents::encode(name, "{}", envelope, error), "invalid event name refused");
  for (const auto* data : {"", "null", "[]", "3", "true", "{bad}"})
    check(!WirelessEvents::encode("ok", data, envelope, error), "event data must be JSON object");
  check(!WirelessEvents::encode("ok", "{\"text\":\"" + std::string(374, 'x') + "\"}", envelope, error),
        "serialized data over 384 bytes refused");
  check(WirelessEvents::encode("sensor", "{\"text\":\"" + std::string(373, 'x') + "\"}", envelope, error),
        "serialized data at 384 bytes accepted");
  auto event = frames(WirelessFrameType::Event, 17, 23, 1, envelope);
  auto request = frames(WirelessFrameType::Request, 17, 23, 90, std::string(201, 'q'));
  auto response = frames(WirelessFrameType::Response, 17, 23, 90, std::string(201, 'r'));
  WirelessEvents events;
  WirelessReassembler requests, responses;
  check(requests.accept(request[0], 0, complete, error) == WirelessAssemblyResult::Incomplete, "request begins");
  check(responses.accept(response[0], 0, complete, error) == WirelessAssemblyResult::Incomplete, "response begins independently");
  check(!events.accept(event[0], 23, 0, error), "fragmented event waits");
  check(!events.accept(request[1], 23, 1, error), "RPC frame cannot enter event state");
  check(requests.accept(request[1], 1, complete, error) == WirelessAssemblyResult::Complete && complete == std::string(201, 'q'),
        "interleaved event/response cannot disrupt incoming RPC");
  for (size_t i = 1; i < event.size(); ++i) events.accept(event[i], 23, 2, error);
  check(events.pending() == 1, "event assembled independently");
  check(responses.accept(response[1], 3, complete, error) == WirelessAssemblyResult::Complete && complete == std::string(201, 'r'),
        "event does not disrupt outgoing RPC response");
  for (const auto& frame : event) check(!events.accept(frame, 23, 4, error), "event duplicate cannot enqueue again");
  check(events.pending() == 1, "event replay deduplicated");
  for (uint32_t i = 2; i <= 10; ++i) {
    check(WirelessEvents::encode("n", "{\"i\":" + std::to_string(i) + "}", envelope, error), "small event encodes");
    auto next = frames(WirelessFrameType::Event, 17, 23, i, envelope);
    check(events.accept(next[0], 23, i + 10, error), "fresh event enqueues");
  }
  check(events.pending() == 8 && events.dropped() == 2, "bounded event queue drops oldest and counts overflow");
  JsonDocument document;
  check(!deserializeJson(document, events.read("02:11:22:33:44:55", 4)), "read response parses");
  check(document["events"].size() == 4 && document["events"][0]["sequence"] == 3 &&
        document["events"][0]["source"] == "02:11:22:33:44:55" && document["events"][0]["data"]["i"] == 3 &&
        document["dropped"] == 2 && document["physical_verified"] == false && events.pending() == 4,
        "read drains bounded oldest-first objects with stable source and cumulative drops");
  check(!events.accept(frames(WirelessFrameType::Event, 18, 22, 1, envelope)[0], 23, 100, error), "old local epoch refused");
  check(events.accept(frames(WirelessFrameType::Event, 18, 23, 1, envelope)[0], 23, 101, error), "new peer epoch starts independent sequence");
  check(!events.accept(frames(WirelessFrameType::Event, 17, 23, 11, envelope)[0], 23, 102, error), "retired peer epoch cannot reactivate");
  check(!events.accept(frames(WirelessFrameType::Event, 18, 23, 2, R"({"name":"bad","data":[]})")[0], 23, 103, error),
        "malformed authenticated event is never queued");
  check(!events.accept(frames(WirelessFrameType::Event, 18, 23, 2, envelope)[0], 23, 104, error), "malformed sequence stays retired");
  check(events.read("peer", 0).empty() && events.read("peer", 5).empty(), "invalid read limit never drains queue");
  WirelessProfile profile;
  document.clear(); deserializeJson(document, R"({"mode":"espnow","peer":"02:12:34:56:78:9A","key":"00112233445566778899aabbccddeeff"})");
  check(parseWirelessProfile(document.as<JsonObjectConst>(), profile, error) && profile.role == "off" && !profile.role_configured &&
        !profile.peer.empty() && !profile.key.empty(), "legacy profile preserves pairing but defaults inactive");
  for (const auto* role : {"off", "master", "slave"}) {
    document["role"] = role;
    check(parseWirelessProfile(document.as<JsonObjectConst>(), profile, error) && profile.role == role && profile.role_configured,
          "all runtime roles parse explicitly");
  }
  std::cout << "Wireless events: validation, RPC isolation, replay, queue overflow, epoch and role profiles passed\n";
}
