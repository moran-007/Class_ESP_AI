#include "wireless_frame.h"
#include "wireless_types.h"
#include <iostream>
#include <stdexcept>

namespace {
void check(bool good, const char* message) {
  if (!good) throw std::runtime_error(message);
}
ai_maker::WirelessFrame decode(const ai_maker::WirelessDatagram& data) {
  ai_maker::WirelessFrame frame;
  std::string error;
  check(ai_maker::decodeWirelessFrame(data.data(), data.size(), frame, error), "decode valid frame");
  return frame;
}
}

int main() {
  using namespace ai_maker;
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
  check(!parseWirelessProfile(input.as<JsonObjectConst>(), profile, error), "off is represented by absent record only");
  check(wirelessAllowedOperation("gpio.write") && wirelessAllowedOperation("session.close") &&
        !wirelessAllowedOperation("device.restore_defaults") && !wirelessAllowedOperation("config.apply") &&
        !wirelessAllowedOperation("servo.move"), "ordinary pin operation whitelist");
  std::cout << "Wireless frame/profile: fragmentation, CRC, reordering, duplicates, expiry and validation passed\n";
}
