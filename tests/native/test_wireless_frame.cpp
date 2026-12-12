#include "wireless_frame.h"
#include "wireless_types.h"
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {
void check(bool good, const char* message) {
  if (!good) throw std::runtime_error(message);
}
ai_maker::WirelessFrame decode(const ai_maker::WirelessDatagram& data,
                              size_t payload_bytes = ai_maker::kWirelessPayloadBytes) {
  ai_maker::WirelessFrame frame;
  std::string error;
  check(ai_maker::decodeWirelessFrame(data.data(), data.size(), frame, error, payload_bytes), "decode valid frame");
  return frame;
}

void testLanFrames() {
  using namespace ai_maker;
  std::string error, complete;
  std::string message(kWirelessMaxBytes, '\0');
  for (size_t i = 0; i < message.size(); ++i) message[i] = static_cast<char>(i * 53);
  std::vector<WirelessDatagram> packets;
  check(kWirelessPayloadBytes == 200 && kWirelessDatagramBytes == 250 && kWirelessFragments == 21,
        "ESP-NOW v1 bounds remain unchanged");
  check(kWirelessLanPayloadBytes == 1400 && kWirelessLanDatagramBytes == 1450,
        "LAN v2 datagrams fit inside the UDP 1460-byte buffer including HMAC");
  check(encodeWirelessMessage(WirelessFrameType::Response, 17, 23, 40, message, packets, error,
                             kWirelessLanPayloadBytes), "encode maximum LAN response");
  check(packets.size() == 3, "4096-byte LAN message needs only three fragments");
  for (const auto& packet : packets) {
    check(packet[4] == 2 && packet.size() + kWirelessTagBytes <= kWirelessLanDatagramBytes,
          "LAN version and full signed datagram bound");
    check(decode(packet, kWirelessLanPayloadBytes).payload_bytes == kWirelessLanPayloadBytes,
          "decoder records the selected non-wire chunk size");
  }
  check(packets.front().size() + kWirelessTagBytes == 1450, "maximum LAN datagram is 1450 bytes");
  WirelessReassembler assembler;
  for (size_t n = packets.size(); n-- > 0;) {
    const auto frame = decode(packets[n], kWirelessLanPayloadBytes);
    check(assembler.accept(frame, 100, complete, error) ==
          (n == 0 ? WirelessAssemblyResult::Complete : WirelessAssemblyResult::Incomplete),
          "LAN fragments reassemble out of order using their own offsets");
    if (n == 2)
      check(assembler.accept(frame, 101, complete, error) == WirelessAssemblyResult::Duplicate,
            "identical LAN duplicate does not overwrite data");
  }
  check(complete == message, "LAN preserves all 4096 binary bytes");
  for (size_t n = 0; n < packets.size(); ++n)
    check(assembler.accept(decode(packets[n], kWirelessLanPayloadBytes), 110, complete, error) ==
          (n == 2 ? WirelessAssemblyResult::Complete : WirelessAssemblyResult::Incomplete),
          "completed LAN duplicate may reassemble for existing replay cache");

  for (size_t bytes : {size_t{1}, size_t{200}, size_t{201}, size_t{1399}, size_t{1400},
                       size_t{1401}, size_t{2799}, size_t{2800}, size_t{2801}, size_t{4095}, size_t{4096}}) {
    std::vector<WirelessDatagram> boundary;
    const std::string text = message.substr(0, bytes);
    check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 50, text, boundary, error,
                               kWirelessLanPayloadBytes), "encode LAN fragment boundary");
    check(boundary.size() == (bytes + kWirelessLanPayloadBytes - 1) / kWirelessLanPayloadBytes,
          "LAN exact chunk boundaries never create an empty extra fragment");
    assembler.reset();
    for (size_t n = 0; n < boundary.size(); ++n)
      check(assembler.accept(decode(boundary[n], kWirelessLanPayloadBytes), 0, complete, error) ==
            (n + 1 == boundary.size() ? WirelessAssemblyResult::Complete : WirelessAssemblyResult::Incomplete),
            "LAN boundary fragments have exact lengths and offsets");
    check(complete == text, "LAN boundary message bytes preserved");
  }

  WirelessFrame frame;
  const auto rejectPacket = [&](const WirelessDatagram& packet, size_t chunk) {
    return !decodeWirelessFrame(packet.data(), packet.size(), frame, error, chunk);
  };
  check(rejectPacket(packets.back(), kWirelessPayloadBytes), "default ESP-NOW decoder rejects LAN v2");
  auto bad = packets[0]; bad[4] = 1;
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "LAN decoder rejects v1 even with a large payload");
  bad = packets[0]; bad[4] = 3;
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "unknown LAN wire version is rejected");
  bad = packets[0]; bad[7] = 4;
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "LAN count must agree with total bytes");
  bad = packets[0]; bad[6] = 3;
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "LAN index cannot exceed three-fragment count");
  bad = packets[0]; bad[28] = 1; bad[29] = 16;
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "LAN total cannot exceed 4096 bytes");
  bad = packets[0]; bad.pop_back();
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "LAN full fragment cannot be truncated");
  bad = packets.back(); bad.push_back(0);
  check(rejectPacket(bad, kWirelessLanPayloadBytes), "LAN final fragment has an exact length");

  std::vector<WirelessDatagram> small_v1, small_v2;
  check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 41, "{}", small_v1, error),
        "encode short v1 packet");
  check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 41, "{}", small_v2, error,
                             kWirelessLanPayloadBytes), "encode short v2 packet");
  check(rejectPacket(small_v1[0], kWirelessLanPayloadBytes) && rejectPacket(small_v2[0], kWirelessPayloadBytes),
        "short messages cannot silently cross LAN/v1 modes either");
  assembler.reset();
  check(assembler.accept(decode(small_v1[0]), 0, complete, error) == WirelessAssemblyResult::Complete &&
        assembler.accept(decode(small_v2[0], kWirelessLanPayloadBytes), 1, complete, error) == WirelessAssemblyResult::Rejected &&
        assembler.accept(decode(small_v1[0]), 2, complete, error) == WirelessAssemblyResult::Complete,
        "short v2 same-sequence message cannot replace or contaminate a v1 stream");
  assembler.reset();
  check(assembler.accept(decode(small_v2[0], kWirelessLanPayloadBytes), 0, complete, error) == WirelessAssemblyResult::Complete &&
        assembler.accept(decode(small_v1[0]), 1, complete, error) == WirelessAssemblyResult::Rejected,
        "short v1 same-sequence message cannot replace a v2 stream either");
  for (size_t chunk : {size_t{0}, size_t{201}, size_t{1399}, size_t{1401}, size_t{4096}, std::numeric_limits<size_t>::max()}) {
    check(!encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 41, "{}", small_v2, error, chunk) && small_v2.empty(),
          "encoder rejects unsupported chunk sizes before division or allocation");
    check(rejectPacket(small_v1[0], chunk), "decoder rejects unsupported chunk size");
    auto invalid = decode(small_v1[0]); invalid.payload_bytes = chunk;
    assembler.reset();
    check(assembler.accept(invalid, 0, complete, error) == WirelessAssemblyResult::Rejected,
          "reassembler independently validates non-wire chunk metadata");
  }
  check(!encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 41,
                              std::string(kWirelessMaxBytes + 1, 'x'), small_v2, error, kWirelessLanPayloadBytes),
        "LAN application limit remains 4096 bytes");

  std::vector<WirelessDatagram> newer, other_mode;
  check(encodeWirelessMessage(WirelessFrameType::Response, 17, 23, 41, message, newer, error, kWirelessLanPayloadBytes),
        "encode newer LAN message");
  check(encodeWirelessMessage(WirelessFrameType::Response, 17, 23, 99, message, other_mode, error),
        "encode same stream in other mode");
  assembler.reset();
  assembler.accept(decode(packets[0], kWirelessLanPayloadBytes), 0, complete, error);
  check(assembler.accept(decode(newer[0], kWirelessLanPayloadBytes), 1, complete, error) == WirelessAssemblyResult::Incomplete,
        "newer LAN sequence supersedes incomplete predecessor");
  check(assembler.accept(decode(packets[1], kWirelessLanPayloadBytes), 2, complete, error) == WirelessAssemblyResult::Rejected,
        "LAN high-water mark rejects stale incomplete message");
  check(assembler.accept(decode(other_mode[0]), 3, complete, error) == WirelessAssemblyResult::Rejected,
        "another carrier cannot advance or contaminate an established stream without reset");
  auto changed = decode(newer[1], kWirelessLanPayloadBytes); ++changed.nonce;
  check(assembler.accept(changed, 4, complete, error) == WirelessAssemblyResult::Rejected, "LAN source nonce remains fixed");
  changed = decode(newer[1], kWirelessLanPayloadBytes); ++changed.target_nonce;
  check(assembler.accept(changed, 4, complete, error) == WirelessAssemblyResult::Rejected, "LAN target nonce remains fixed");
  changed = decode(newer[1], kWirelessLanPayloadBytes); changed.type = WirelessFrameType::Request;
  check(assembler.accept(changed, 4, complete, error) == WirelessAssemblyResult::Rejected, "LAN frame type remains fixed");
  check(assembler.accept(decode(newer[1], kWirelessLanPayloadBytes), 5, complete, error) == WirelessAssemblyResult::Incomplete &&
        assembler.accept(decode(newer[2], kWirelessLanPayloadBytes), 6, complete, error) == WirelessAssemblyResult::Complete &&
        complete == message, "rejected stream/mode changes leave current LAN assembly intact");
  assembler.reset();
  check(assembler.accept(decode(other_mode[0]), 7, complete, error) == WirelessAssemblyResult::Incomplete,
        "explicit reset permits a switch back to ESP-NOW chunking");

  assembler.reset();
  assembler.accept(decode(packets[0], kWirelessLanPayloadBytes), 0, complete, error);
  changed = decode(packets[1], kWirelessLanPayloadBytes); ++changed.crc;
  check(assembler.accept(changed, 1, complete, error) == WirelessAssemblyResult::Rejected &&
        assembler.accept(decode(packets[1], kWirelessLanPayloadBytes), 2, complete, error) == WirelessAssemblyResult::Rejected,
        "LAN metadata mismatch invalidates the sequence permanently");
  assembler.reset();
  assembler.accept(decode(packets[0], kWirelessLanPayloadBytes), 0, complete, error);
  changed = decode(packets[0], kWirelessLanPayloadBytes); changed.payload[0] ^= 1;
  check(assembler.accept(changed, 1, complete, error) == WirelessAssemblyResult::Rejected,
        "LAN conflicting duplicate invalidates the sequence");
  assembler.reset();
  assembler.accept(decode(packets[0], kWirelessLanPayloadBytes), 0xfffffff0U, complete, error);
  check(assembler.accept(decode(packets[1], kWirelessLanPayloadBytes), 0x20U, complete, error) == WirelessAssemblyResult::Incomplete &&
        assembler.accept(decode(packets[2], kWirelessLanPayloadBytes), 0x21U, complete, error) == WirelessAssemblyResult::Complete,
        "LAN timeout arithmetic tolerates millis wrap");
  assembler.reset();
  assembler.accept(decode(packets[0], kWirelessLanPayloadBytes), 0, complete, error);
  check(assembler.accept(decode(packets[1], kWirelessLanPayloadBytes), kWirelessAssemblyMs, complete, error) == WirelessAssemblyResult::Rejected,
        "LAN expiry remains bounded without retrying old sequence");

  for (auto type : {WirelessFrameType::Hello, WirelessFrameType::HelloAck}) {
    check(encodeWirelessMessage(type, 17, type == WirelessFrameType::Hello ? 0 : 23, 42, "", packets, error,
                               kWirelessLanPayloadBytes), "LAN greeting encodes without application data");
    check(packets.size() == 1 && packets[0].size() == kWirelessHeaderBytes && packets[0][4] == 2,
          "LAN greetings remain single empty version-2 frames");
    assembler.reset();
    check(assembler.accept(decode(packets[0], kWirelessLanPayloadBytes), 0, complete, error) == WirelessAssemblyResult::Complete &&
          complete.empty(), "LAN empty greeting reassembles");
    check(rejectPacket(packets[0], kWirelessPayloadBytes), "v1 refuses empty v2 greetings");
    auto extra = packets[0]; extra.push_back(0);
    check(rejectPacket(extra, kWirelessLanPayloadBytes), "greeting cannot hide a payload");
    check(!encodeWirelessMessage(type, 17, type == WirelessFrameType::Hello ? 0 : 23, 42, "x", packets, error,
                                 kWirelessLanPayloadBytes), "LAN greeting payload is prohibited");
  }
}

void testPresenceFrames() {
  using namespace ai_maker;
  std::string error;
  std::vector<WirelessDatagram> packets;
  for (size_t chunk : {kWirelessPayloadBytes, kWirelessLanPayloadBytes}) {
    for (auto type : {static_cast<WirelessFrameType>(5), static_cast<WirelessFrameType>(6)}) {
      const uint64_t target = static_cast<uint8_t>(type) == 5 ? 0 : 23;
      check(encodeWirelessMessage(type, 17, target, 42, "", packets, error, chunk),
            "presence control frame encodes without application data");
      check(packets.size() == 1 && packets[0].size() == kWirelessHeaderBytes,
            "presence is one empty control frame");
      auto frame = decode(packets[0], chunk);
      check(frame.crc == wirelessCrc32("") && frame.total == 0 && frame.count == 1 && frame.index == 0,
            "presence frame has canonical empty CRC and fragment shape");
      auto reject = [&](WirelessDatagram bad) {
        WirelessFrame rejected;
        return !decodeWirelessFrame(bad.data(), bad.size(), rejected, error, chunk);
      };
      auto bad = packets[0]; bad.push_back('x');
      check(reject(bad), "presence cannot hide an application payload");
      bad = packets[0]; bad[30] ^= 1;
      check(reject(bad), "presence control CRC must be the empty CRC");
      bad = packets[0]; bad[7] = 2;
      check(reject(bad), "presence cannot be fragmented");
      bad = packets[0]; bad[6] = 1;
      check(reject(bad), "presence fragment index must be zero");
      check(!encodeWirelessMessage(type, 17, target, 42, "x", packets, error, chunk),
            "presence rejects application text");
      check(!encodeWirelessMessage(type, 17, target ? 0 : 23, 42, "", packets, error, chunk),
            "presence probe is unbound and acknowledgement is boot-bound");
    }
  }
}

void testEventFrames() {
  using namespace ai_maker;
  std::string error;
  std::vector<WirelessDatagram> packets;
  const auto event = static_cast<WirelessFrameType>(7);
  for (size_t chunk : {kWirelessPayloadBytes, kWirelessLanPayloadBytes}) {
    check(encodeWirelessMessage(event, 17, 23, 1, std::string(512, 'x'), packets, error, chunk),
          "event type 7 accepts bounded nonempty application data");
    check(decode(packets[0], chunk).type == event, "event wire type remains 7");
    check(!encodeWirelessMessage(event, 17, 23, 1, "", packets, error, chunk), "empty event refused");
    check(!encodeWirelessMessage(event, 17, 23, 1, std::string(513, 'x'), packets, error, chunk), "oversized event refused");
    check(!encodeWirelessMessage(event, 17, 0, 1, "{}", packets, error, chunk), "event requires target epoch");
  }
}
}

int main() {
  using namespace ai_maker;
  testLanFrames();
  testPresenceFrames();
  testEventFrames();
  std::string error, complete;
  std::vector<WirelessDatagram> packets;
  const std::string message(4096, 'x');
  check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 1, message, packets, error), "encode maximum request");
  check(packets.size() == 21 && packets.front().size() + kWirelessTagBytes == 250, "bounded 200 byte fragments");
  check(packets[0][8] == 17 && packets[0][16] == 23 && packets[0][24] == 1 && packets[0][28] == 0 && packets[0][29] == 16,
        "wire fields have deterministic little-endian encoding");
  WirelessReassembler assembler;
  for (size_t n = packets.size(); n-- > 0;) {
    auto frame = decode(packets[n]);
    const auto result = assembler.accept(frame, 100, complete, error);
    check(result == (n == 0 ? WirelessAssemblyResult::Complete : WirelessAssemblyResult::Incomplete), "out-of-order assembly");
    if (n == packets.size() - 1)
      check(assembler.accept(frame, 101, complete, error) == WirelessAssemblyResult::Duplicate, "duplicate fragment ignored");
  }
  check(complete == message, "full message preserved");
  check(!encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 1, std::string(4097, 'x'), packets, error), "oversize rejected");
  check(!encodeWirelessMessage(WirelessFrameType::Request, 17, 0, 1, "{}", packets, error), "request requires target boot nonce");
  check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 2, std::string(201, 'a'), packets, error), "two fragments");
  assembler.reset();
  check(assembler.accept(decode(packets[0]), 100, complete, error) == WirelessAssemblyResult::Incomplete, "partial message");
  check(assembler.accept(decode(packets[1]), 100 + kWirelessAssemblyMs, complete, error) == WirelessAssemblyResult::Rejected, "expired assembly rejected");
  check(assembler.accept(decode(packets[0]), 100 + kWirelessAssemblyMs + 1, complete, error) == WirelessAssemblyResult::Rejected, "late expired fragments cannot restart same message");
  {
    // Rotating incomplete messages must not evict the refusal of an older GPIO request.
    std::vector<WirelessDatagram> a, b, c;
    check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 1, std::string(201, 'a'), a, error), "encode late A");
    check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 2, std::string(201, 'b'), b, error), "encode incomplete B");
    check(encodeWirelessMessage(WirelessFrameType::Request, 17, 23, 3, std::string(201, 'c'), c, error), "encode incomplete C");
    assembler.reset();
    assembler.accept(decode(a[0]), 0, complete, error);
    assembler.accept(decode(b[0]), 750, complete, error);
    assembler.accept(decode(c[0]), 1500, complete, error);
    assembler.accept(decode(a[1]), 2250, complete, error);
    check(assembler.accept(decode(a[0]), 2251, complete, error) == WirelessAssemblyResult::Rejected,
          "expired A cannot revive after incomplete B and C expire");
    assembler.reset();
    check(assembler.accept(decode(a[0]), 0, complete, error) == WirelessAssemblyResult::Incomplete, "start interleaved A");
    check(assembler.accept(decode(b[0]), 1, complete, error) == WirelessAssemblyResult::Incomplete, "higher sequence immediately supersedes incomplete A");
    check(assembler.accept(decode(a[1]), 2, complete, error) == WirelessAssemblyResult::Rejected, "lower sequence cannot interrupt newer assembly");
    check(assembler.accept(decode(b[1]), 3, complete, error) == WirelessAssemblyResult::Complete && complete == std::string(201, 'b'),
          "newer assembly remains intact after stale fragment");
    check(assembler.accept(decode(b[0]), 4, complete, error) == WirelessAssemblyResult::Incomplete &&
          assembler.accept(decode(b[1]), 5, complete, error) == WirelessAssemblyResult::Complete,
          "completed duplicate can reassemble for driver cache without changing sequence");
    auto other_boot = decode(c[0]); other_boot.nonce = 18;
    check(assembler.accept(other_boot, 6, complete, error) == WirelessAssemblyResult::Rejected,
          "another boot cannot evict stream high-water mark without explicit authenticated reset");
    check(assembler.accept(decode(a[0]), 7, complete, error) == WirelessAssemblyResult::Rejected, "cross-boot rejection preserves old sequence refusal");

    assembler.reset();
    auto corrupt_a = decode(a[0]); corrupt_a.payload[0] ^= 1;
    assembler.accept(corrupt_a, 0, complete, error);
    check(assembler.accept(decode(a[1]), 1, complete, error) == WirelessAssemblyResult::Rejected, "CRC failure invalidates sequence");
    check(assembler.accept(decode(a[0]), 2, complete, error) == WirelessAssemblyResult::Rejected, "CRC failure cannot restart same sequence");
    assembler.accept(decode(b[0]), 3, complete, error);
    assembler.accept(decode(c[0]), 4, complete, error);
    check(assembler.accept(decode(a[1]), 5, complete, error) == WirelessAssemblyResult::Rejected &&
          assembler.accept(decode(a[0]), 6, complete, error) == WirelessAssemblyResult::Rejected,
          "CRC-rejected A stays retired after incomplete B and C");

    assembler.reset();
    assembler.accept(decode(a[0]), 0, complete, error);
    check(assembler.accept(corrupt_a, 1, complete, error) == WirelessAssemblyResult::Rejected, "conflicting duplicate invalidates sequence");
    assembler.accept(decode(b[0]), 2, complete, error);
    assembler.accept(decode(c[0]), 3, complete, error);
    check(assembler.accept(decode(a[1]), 4, complete, error) == WirelessAssemblyResult::Rejected &&
          assembler.accept(decode(a[0]), 5, complete, error) == WirelessAssemblyResult::Rejected,
          "conflict-rejected A stays retired after incomplete B and C");
    assembler.reset();
    check(assembler.accept(other_boot, 0, complete, error) == WirelessAssemblyResult::Incomplete,
          "explicit reset allows a newly authenticated boot stream");
  }
  assembler.reset();
  auto corrupt = packets;
  corrupt[0].back() ^= 1;
  check(assembler.accept(decode(corrupt[0]), 0, complete, error) == WirelessAssemblyResult::Incomplete, "first corrupt fragment waits");
  check(assembler.accept(decode(corrupt[1]), 1, complete, error) == WirelessAssemblyResult::Rejected, "whole-message CRC rejects corruption");
  auto bad = packets[0];
  bad[7] += 1;
  WirelessFrame frame;
  check(!decodeWirelessFrame(bad.data(), bad.size(), frame, error), "inconsistent fragment count rejected");
  bad = packets[0]; bad.pop_back();
  check(!decodeWirelessFrame(bad.data(), bad.size(), frame, error), "short payload rejected");
  bad = packets[0]; bad[6] = 2;
  check(!decodeWirelessFrame(bad.data(), bad.size(), frame, error), "fragment index cannot exceed count");
  bad = packets[0]; bad[4] = 2;
  check(!decodeWirelessFrame(bad.data(), bad.size(), frame, error), "unknown protocol version rejected");
  assembler.reset();
  auto first = decode(packets[0]);
  check(assembler.accept(first, 0, complete, error) == WirelessAssemblyResult::Incomplete, "begin duplicate conflict case");
  first.payload[0] ^= 1;
  check(assembler.accept(first, 1, complete, error) == WirelessAssemblyResult::Rejected, "conflicting duplicate rejected");
  check(assembler.accept(decode(packets[1]), 2, complete, error) == WirelessAssemblyResult::Rejected, "conflicting message stays invalid");
  assembler.reset();
  first = decode(packets[0]);
  assembler.accept(first, 0xfffffff0U, complete, error);
  check(assembler.accept(decode(packets[1]), 0x20U, complete, error) == WirelessAssemblyResult::Complete, "expiry arithmetic handles millis wrap");
  check(wirelessCrc32("123456789") == 0xcbf43926U, "standard CRC32 vector");
  check(encodeWirelessMessage(WirelessFrameType::Hello, 17, 0, 3, "", packets, error), "hello carries no application data");
  assembler.reset();
  check(assembler.accept(decode(packets[0]), 0, complete, error) == WirelessAssemblyResult::Complete && complete.empty(), "empty hello reassembles");

  WirelessReplayWindow replay;
  check(!replay.selectPeer(0) && replay.selectPeer(1), "peer needs nonzero boot nonce");
  check(replay.inspect(1, 2) == WirelessReplayResult::Fresh, "first request is fresh");
  replay.commit(2);
  check(replay.inspect(1, 2) == WirelessReplayResult::Duplicate && replay.inspect(1, 1) == WirelessReplayResult::Stale,
        "executed duplicate and older request never execute again");
  check(replay.selectPeer(2) && !replay.selectPeer(1), "retired master boot cannot reactivate");
  check(replay.inspect(1, 100) == WirelessReplayResult::Stale && replay.inspect(2, 1) == WirelessReplayResult::Fresh,
        "new master sequence starts independently");
  for (uint64_t boot = 3; boot <= 16; ++boot) check(replay.selectPeer(boot), "bounded distinct master boots");
  check(!replay.selectPeer(17) && replay.selectPeer(16), "full replay window refuses unknown boots but retains current peer");
  {
    WirelessReplayWindow current_peer;
    check(current_peer.selectPeer(300), "active master C");
    current_peer.commit(9);
    WirelessFrame historical_hello;
    historical_hello.type = WirelessFrameType::Hello; historical_hello.nonce = 100;
    historical_hello.sequence = 1; historical_hello.target_nonce = 0;
    check(!current_peer.selectRequestPeer(historical_hello, 23), "historical hello A cannot retire active master C");
    check(current_peer.inspect(300, 10) == WirelessReplayResult::Fresh, "C next request remains fresh after historical hello");
    auto new_request = historical_hello;
    new_request.type = WirelessFrameType::Request; new_request.target_nonce = 22;
    check(!current_peer.selectRequestPeer(new_request, 23), "request for an older slave boot cannot change active master");
    check(current_peer.inspect(300, 10) == WirelessReplayResult::Fresh, "wrong target leaves current master intact");
    new_request.target_nonce = 23;
    check(current_peer.selectRequestPeer(new_request, 23), "only current-target authenticated request selects a new master boot");
    check(current_peer.inspect(100, 1) == WirelessReplayResult::Fresh && !current_peer.selectPeer(300),
          "actual new-master request retires previous boot");
  }

  WirelessProfile profile;
  JsonDocument input;
  check(!deserializeJson(input, R"({"mode":"espnow","peer":"02:12:34:56:78:9A","key":"00112233445566778899aabbccddeeff","channel":6,"port":8765})"), "profile JSON");
  check(parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "valid espnow profile");
  input["peer"] = "01:12:34:56:78:9a";
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "multicast MAC rejected");
  input["mode"] = "lan"; input["peer"] = "192.168.1.2";
  check(parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "valid LAN profile");
  input["peer"] = "192.168.1.255";
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "broadcast-like LAN peer rejected");
  input["peer"] = "192.168.1.2"; input["extra"] = true;
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "unknown field rejected");
  input.remove("extra"); input["port"] = true;
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "bool is not integer port");
  input["port"] = nullptr;
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "explicit null is not a default port");
  input.remove("port"); input.remove("channel");
  check(parseWirelessProfile(input.as<JsonObjectConst>(), profile, error) && profile.port == 8765 && profile.channel == 6,
        "optional port and channel have stable defaults");
  for (const auto* peer : {"255.255.255.255", "224.1.2.3", "127.0.0.1", "0.1.2.3", "192.168.1.0", "192.168.001.2", "192.168.1.2.3"}) {
    input["peer"] = peer;
    check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "non-unicast/ambiguous peer rejected");
  }
  input["peer"] = "192.168.1.2"; input["key"] = "00112233445566778899aabbccddeefg";
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "nonhex key rejected");
  input["key"] = "00112233445566778899aabbccddeeff"; input["channel"] = 14;
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "invalid channel rejected");
  input["channel"] = 6; input["mode"] = "off";
  check(parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "off preserves valid paired settings");
  input.clear(); input["mode"] = "off"; input["role"] = "master";
  check(parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "minimal off role profile is valid");
  input["role"] = "disabled";
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "unknown software role rejected");
  input["role"] = nullptr;
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "explicit null role rejected");
  input["role"] = "slave"; input["mode"] = "lan";
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "active carrier still requires peer and key");
  check(wirelessAllowedOperation("gpio.write") && wirelessAllowedOperation("session.close") &&
        !wirelessAllowedOperation("device.restore_defaults") && !wirelessAllowedOperation("config.apply") &&
        !wirelessAllowedOperation("servo.move"), "ordinary pin operation whitelist");
  std::cout << "Wireless frame/profile: ESP-NOW v1, LAN v2, fragmentation, CRC, reordering, duplicates, expiry and validation passed\n";
}
