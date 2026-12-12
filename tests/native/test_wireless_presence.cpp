#include "wireless_presence.h"
#include <iostream>
#include <stdexcept>

namespace {
void check(bool good, const char* message) {
  if (!good) throw std::runtime_error(message);
}
void proveChallenge() {
  using namespace ai_maker;
  WirelessPresence presence;
  uint32_t sequence = 0, age = 0;
  presence.reset(100);
  check(!presence.nextProbe(0, sequence) && !presence.connected(0), "not-ready cannot probe or connect");
  presence.setReady(true, 10);
  check(!presence.connected(10) && !presence.lastSeenAge(10, age), "radio-ready is not mutual presence");
  check(presence.nextProbe(10, sequence) && sequence == 1, "first ready poll sends independent probe 1");
  check(!presence.acceptAck(200, 100, 0, 11) && !presence.acceptAck(200, 99, 1, 11) &&
        !presence.acceptAck(0, 100, 1, 11) && !presence.acceptAck(200, 100, 2, 11),
        "wrong boot, source or sequence cannot confirm presence");
  check(!presence.connected(11), "receiving no matching Ack never connects a one-way link");
  check(presence.acceptAck(200, 100, 1, 20) && presence.connected(20), "fresh authenticated pending Ack connects");
  check(!presence.acceptAck(200, 100, 1, 200) && presence.lastSeenAge(200, age) && age == 180,
        "duplicate Ack does not refresh last seen");
  check(!presence.nextProbe(1009, sequence) && presence.nextProbe(1010, sequence) && sequence == 2,
        "both roles probe once each second on a separate monotonic sequence");
  check(!presence.acceptAck(200, 100, 1, 1011), "previous challenge Ack cannot satisfy current challenge");
  check(!presence.acceptAck(200, 100, 2, 1610), "Ack at the 600ms boundary is expired");
  check(presence.connected(4019) && !presence.connected(4020), "four seconds without a matching Ack disconnects");
  presence.setReady(true, 4020);
  check(presence.nextProbe(4020, sequence) && sequence == 3 && presence.acceptAck(201, 100, 3, 4021),
        "a freshly responding rebooted peer reconnects without changing application epoch");
  presence.setReady(false, 4022);
  check(!presence.connected(4022) && !presence.acceptAck(201, 100, 3, 4023), "readiness loss disconnects immediately");
  presence.setReady(true, 4024);
  check(!presence.connected(4024) && presence.nextProbe(4024, sequence) && sequence == 4,
        "radio reconnect requires a fresh challenge and never reuses a health sequence");
  check(presence.acceptAck(201, 100, 4, 4025), "new challenge after transport recovery reconnects");
  presence.reset(101);
  presence.setReady(true, 0);
  check(presence.nextProbe(0, sequence) && sequence == 1 && !presence.acceptAck(201, 100, 1, 1),
        "reset uses new local boot and rejects previous-boot Ack");
}
void proveWrapAndExhaustion() {
  using namespace ai_maker;
  WirelessPresence presence(2);
  uint32_t sequence = 0, age = 0;
  presence.reset(100);
  presence.setReady(true, 0xffffff00U);
  check(presence.nextProbe(0xffffff00U, sequence) && sequence == 1 &&
        presence.acceptAck(200, 100, 1, 0xfffffff0U), "probe challenge spans clock wrap");
  check(presence.lastSeenAge(0x10U, age) && age == 32 && presence.connected(0x10U), "age and online tolerate millis wrap");
  check(!presence.nextProbe(0x2e7U, sequence) && presence.nextProbe(0x2e8U, sequence) && sequence == 2,
        "probe schedule tolerates millis wrap");
  check(!presence.acceptAck(200, 100, 2, 0x540U), "pending deadline tolerates millis wrap");
  check(presence.exhausted() && !presence.nextProbe(0x6d0U, sequence), "sequence cap stops probing instead of reusing a challenge");
  presence.setReady(false, 0x6d1U); presence.setReady(true, 0x6d2U);
  check(!presence.nextProbe(0x6d2U, sequence), "readiness toggles cannot reset exhausted sequence");
  check(!presence.connected(0xf90U), "online timeout also spans millis wrap");
  presence.reset(101); presence.setReady(true, 0);
  check(presence.nextProbe(0, sequence) && sequence == 1 && !presence.exhausted(), "explicit new-boot reset restores a fresh sequence");
  WirelessPresence late;
  late.reset(300); late.setReady(true, 0xffffff00U); late.nextProbe(0xffffff00U, sequence);
  check(!late.acceptAck(400, 300, sequence, 0x158U) && !late.connected(0x158U), "late first Ack across wrap never lights online");
}
void provePeerEpochFence() {
  using namespace ai_maker;
  WirePeerEpoch peer;
  check(peer.nonce() == 0 && !peer.confirmProbe(0, 1) && !peer.confirmProbe(100, 0) &&
        !peer.confirmHandshake(0, 1) && peer.nonce() == 0,
        "invalid nonce or sequence never confirms a peer epoch");
  check(peer.confirmHandshake(50, 0) && peer.nonce() == 50,
        "first authenticated handshake accepts a zero watermark before any probe is allocated");
  check(peer.confirmProbe(100, 1) && peer.nonce() == 100, "Probe 1 confirms old peer boot");
  check(peer.confirmHandshake(200, 1) && peer.nonce() == 200, "current matched HelloAck confirms new boot and probe floor");
  check(!peer.confirmProbe(100, 1) && peer.nonce() == 200,
        "late old ProbeAck allocated before new HelloAck cannot roll event target back");
  check(peer.confirmProbe(200, 1) && peer.nonce() == 200, "same-epoch ProbeAck remains valid");
  check(peer.confirmProbe(300, 2) && peer.nonce() == 300, "a newly allocated Probe 2 can confirm another boot");
  check(!peer.confirmProbe(200, 1) && peer.nonce() == 300, "new probe epoch also fences older observations");
  check(peer.confirmHandshake(400, 5) && peer.confirmProbe(400, 4) &&
        !peer.confirmProbe(300, 5) && peer.nonce() == 400, "same-peer old observation cannot lower the probe floor");
  check(peer.confirmHandshake(400, 0) && !peer.confirmProbe(300, 5), "handshake watermark cannot lower an established floor");
  check(peer.confirmProbe(500, 6) && peer.nonce() == 500, "future fresh probe can still follow a handshake fence");
  WirePeerEpoch rebuilt;
  check(rebuilt.nonce() == 0 && rebuilt.confirmProbe(600, 1), "new Impl starts with empty independent epoch state");
}
}
int main() {
  proveChallenge(); proveWrapAndExhaustion(); provePeerEpochFence();
  std::cout << "Wireless presence: fresh challenges, replay refusal, one-way silence, expiry, reconnect, wrap and exhaustion passed\n";
}
