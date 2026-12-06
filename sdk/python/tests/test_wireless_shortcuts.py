"""RAM node presets use real SDK framing, without physical wireless hardware."""

import threading
import unittest
from unittest.mock import patch

from ai_robot import ConnectionLostError, DeviceError, ProtocolError, RequestTimeout, Robot, UnsupportedCapability
from test_sdk import response
from test_wireless import KEY, MAC, WirelessWire, status


OTHER_MAC = "02:AA:BB:CC:DD:EE"


class ShortcutTests(unittest.TestCase):
    def connect(self, *, snapshot=None, wifi=None, wifi_capability=True,
                capability=True, extra=None, read_only=False):
        def mutate(request, result):
            if request["op"] == "device.info":
                result["data"]["capabilities"].update(wifi_provisioning=wifi_capability,
                                                     restore_defaults=True)
            elif request["op"] == "wifi.status":
                result["data"] = dict(state="connected", ip="192.168.1.10") if wifi is None else wifi
            elif request["op"] == "device.restore_defaults":
                result["data"] = dict(restored=True, **request["args"], reboot_scheduled=True)
            return extra(request, result) if extra is not None else result
        wire = WirelessWire(snapshot=snapshot or status(mode="lan", peer="192.168.1.20"),
                            capability=capability, outer_mutate=mutate)
        robot = Robot(transport=wire, heartbeat_interval=None, timeout=.03, read_only=read_only)
        self.addCleanup(robot.close)
        return robot, wire

    def test_robot_aliases_stage_in_any_order_without_io_and_save_once(self):
        for code_first in (True, False):
            robot, wire = self.connect()
            before = len(wire.requests)
            if code_first: self.assertEqual(robot.配对码(KEY.upper()), KEY)
            self.assertEqual(robot.NOW(OTHER_MAC, channel=11), OTHER_MAC.lower())
            if not code_first: self.assertEqual(robot.pairing_code(KEY), KEY)
            self.assertEqual(robot.配对码(), KEY)
            self.assertEqual(len(wire.requests), before)
            self.assertEqual(robot.配对(), dict(saved=True, reboot_required=True))
            self.assertEqual(wire.requests[-1]["args"], dict(mode="espnow", peer=OTHER_MAC.lower(),
                             key=KEY, channel=11, port=8765))
            self.assertNotIn(KEY, repr(vars(robot.wireless)))
            before = len(wire.requests)
            with self.assertRaises(ValueError): robot.pair()
            self.assertEqual(len(wire.requests), before)

    def test_generated_codes_are_independent_per_slot_and_can_be_shared_between_boards(self):
        first, wire = self.connect()
        second, _ = self.connect(snapshot=status(role="slave"))
        before = len(wire.requests)
        codes = [f"{index:032x}" for index in range(1, 17)]
        with patch("ai_robot.wireless.secrets.token_hex", side_effect=codes) as generate:
            for index, expected in enumerate(codes, 1):
                self.assertEqual(first.pairing_code(index=index), expected)
                self.assertEqual(first.配对码(index=index), expected)
            self.assertEqual(generate.call_count, 16)
        self.assertEqual(second.配对码(first.配对码(index=3), index=3), codes[2])
        self.assertEqual(len(wire.requests), before)
        self.assertNotIn(codes[2], repr(first.wireless))

    def test_local_ip_uses_current_wifi_not_active_wireless_profile(self):
        robot, wire = self.connect(snapshot=status(mode="off", configured=False, ready=False, ip=""))
        self.assertEqual(robot.mac(), MAC.lower())
        self.assertEqual(robot.ip(), "192.168.1.10")
        self.assertIn("wifi.status", [request["op"] for request in wire.requests])
        self.assertEqual(robot.ip1(), "")
        robot, _ = self.connect()
        self.assertEqual(robot.ip2(), "")  # No preset is inferred from the active peer.

    def test_local_ip_is_empty_for_espnow_unavailable_wifi_or_stale_invalid_address(self):
        for snapshot, available in ((status(mode="espnow"), True), (status(mode="off"), False)):
            robot, wire = self.connect(snapshot=snapshot, wifi_capability=available)
            self.assertEqual(robot.ip(), "")
            self.assertNotIn("wifi.status", [r["op"] for r in wire.requests])
        for wifi in (dict(state="connecting", ip="192.168.1.10"),
                     dict(state="disconnected", ip="192.168.1.10"),
                     dict(state="connected", ip=""), dict(state="connected", ip="bad"),
                     dict(state="connected", ip="0.0.0.0"),
                     dict(state="connected", ip="224.0.0.1"),
                     dict(state="connected", ip=3232235786),
                     dict(state="connected", ip="192.168.01.10")):
            robot, _ = self.connect(wifi=wifi)
            self.assertEqual(robot.ip(), "")

    def test_all_sixteen_ip_presets_are_ram_only_and_pair_selects_exact_port(self):
        robot, wire = self.connect()
        before = len(wire.requests)
        for index in range(1, 17):
            method = getattr(robot, f"ip{index}")
            self.assertEqual(method(), "")
            self.assertEqual(method(f"192.168.1.{index}", port=9000 + index), f"192.168.1.{index}")
            self.assertEqual(robot.ip(index), f"192.168.1.{index}")
        self.assertEqual(len(wire.requests), before)
        robot.pairing_code(KEY, index=3)
        robot.pairing_code("f" * 32, index=16)
        robot.pair(3)
        self.assertEqual(wire.requests[-1]["args"],
                         dict(mode="lan", peer="192.168.1.3", key=KEY, channel=6, port=9003))
        self.assertEqual(robot.ip3(), "192.168.1.3")
        self.assertEqual(robot.配对码(index=16), "f" * 32)
        self.assertNotIn(KEY, repr(vars(robot.wireless)))
        before = len(wire.requests)
        with self.assertRaises(ValueError): robot.配对(16)  # Single-peer firmware, no loop of saves.
        self.assertEqual(len(wire.requests), before)

    def test_pair_sixteen_uses_that_groups_key_and_port(self):
        robot, wire = self.connect()
        robot.ip16("192.168.1.60", port=9016)
        robot.配对码(KEY, index=16)
        robot.配对(16)
        self.assertEqual(wire.requests[-1]["args"],
                         dict(mode="lan", peer="192.168.1.60", key=KEY, channel=6, port=9016))

    def test_switching_one_groups_mode_preserves_only_its_own_explicit_key(self):
        robot, wire = self.connect()
        robot.配对码(KEY, index=3)
        robot.NOW(OTHER_MAC, index=3, channel=11)
        robot.ip3("192.168.1.30", port=9000)
        self.assertEqual(robot.配对码(index=3), KEY)
        robot.NOW(OTHER_MAC, index=3, channel=9)
        self.assertEqual(robot.ip3(), "")
        robot.pair(3)
        self.assertEqual(wire.requests[-1]["args"],
                         dict(mode="espnow", peer=OTHER_MAC.lower(), key=KEY, channel=9, port=8765))

    def test_invalid_index_or_setter_does_not_overwrite_group_or_echo_bad_code(self):
        robot, wire = self.connect()
        robot.ip3("192.168.1.30", port=9000)
        robot.配对码(KEY, index=3)
        before = len(wire.requests)
        for index in (0, 17, -1, True, 1.0, "3", None):
            actions = (lambda: robot.NOW(OTHER_MAC, index=index),
                       lambda: robot.pairing_code(index=index), lambda: robot.pair(index))
            if index is not None:
                actions += (lambda: robot.ip(index),)
            for action in actions:
                with self.assertRaises(ValueError): action()
        for action in (lambda: robot.NOW("bad", index=3), lambda: robot.NOW(OTHER_MAC, index=3, channel=True),
                       lambda: robot.NOW(OTHER_MAC, index=3, channel=14), lambda: robot.ip3("0.0.0.0"),
                       lambda: robot.ip3("127.0.0.1"), lambda: robot.ip3("192.168.1.0"),
                       lambda: robot.ip3("192.168.1.255"), lambda: robot.ip3(3),
                       lambda: robot.ip3("192.168.1.30", port=1023),
                       lambda: robot.pairing_code("sensitive-bad-key", index=3),
                       lambda: robot.ip(address="192.168.1.40")):
            with self.assertRaises(ValueError) as error: action()
            self.assertNotIn("sensitive-bad-key", str(error.exception))
        self.assertEqual(len(wire.requests), before)
        robot.pair(3)
        self.assertEqual(wire.requests[-1]["args"]["port"], 9000)
        self.assertEqual(wire.requests[-1]["args"]["key"], KEY)

    def test_incomplete_group_does_not_borrow_active_peer_or_another_groups_code(self):
        robot, wire = self.connect()
        robot.配对码(KEY, index=1)
        robot.ip3("192.168.1.30")
        before = len(wire.requests)
        for index in (1, 3, 16):
            with self.assertRaises(ValueError): robot.pair(index)
        self.assertEqual(len(wire.requests), before)
        robot.配对码(KEY, index=3)
        robot.pair(3)

    def test_read_only_allows_getters_but_no_staging_or_save(self):
        robot, wire = self.connect(read_only=True)
        self.assertEqual(robot.mac(), MAC)
        self.assertEqual(robot.ip(), "192.168.1.10")
        self.assertEqual(robot.ip2(), "")
        before = len(wire.requests)
        for action in (lambda: robot.NOW(OTHER_MAC), lambda: robot.ip2("192.168.1.30"),
                       robot.pairing_code, lambda: robot.pairing_code(KEY), robot.pair):
            with self.assertRaises(UnsupportedCapability): action()
        self.assertEqual(len(wire.requests), before)

    def test_old_firmware_refuses_all_shortcuts_before_io(self):
        robot, wire = self.connect(capability=False)
        before = len(wire.requests)
        for action in (robot.mac, robot.ip, robot.ip1, lambda: robot.NOW(OTHER_MAC),
                       robot.pairing_code, robot.pair, robot.从机):
            with self.assertRaises(UnsupportedCapability): action()
        self.assertEqual(len(wire.requests), before)

    def test_node_explicit_group_matches_active_mode_address_and_transport_parameters(self):
        for snapshot, set_group in (
            (status(), lambda r: r.NOW(status()["peer"].upper(), index=3)),
            (status(mode="lan", peer="192.168.1.30", port=9003), lambda r: r.ip3("192.168.1.30", port=9003))):
            robot, wire = self.connect(snapshot=snapshot)
            set_group(robot)
            with robot.从机(3) as node: node.led.off()
            self.assertEqual(wire.remote.requests[-1]["op"], "session.close")
        for set_group in (lambda r: r.NOW("02:99:99:99:99:99", index=3),
                          lambda r: r.NOW(status()["peer"], index=3, channel=11),
                          lambda r: r.ip3("192.168.1.30")):
            robot, wire = self.connect(snapshot=status())
            set_group(robot)
            with self.assertRaisesRegex(UnsupportedCapability, "一个"): robot.从机(3)
            self.assertFalse(wire.remote.requests)
        robot, wire = self.connect(snapshot=status(mode="lan", peer="192.168.1.30", port=9000))
        robot.ip3("192.168.1.30", port=9001)
        with self.assertRaises(UnsupportedCapability): robot.从机(3)
        self.assertFalse(wire.remote.requests)

    def test_missing_node_group_and_pending_selected_code_never_control_old_peer(self):
        robot, wire = self.connect()
        with self.assertRaises(UnsupportedCapability): robot.从机(16)
        robot.NOW(OTHER_MAC)
        with self.assertRaises(UnsupportedCapability): robot.从机()
        self.assertFalse(wire.remote.requests)
        robot, wire = self.connect()
        robot.配对码(KEY)
        with self.assertRaises(ValueError): robot.从机()
        self.assertFalse(wire.remote.requests)
        robot, wire = self.connect(snapshot=status())
        robot.NOW(status()["peer"])
        robot.配对码(KEY)
        with self.assertRaises(ValueError): robot.从机()
        self.assertFalse(wire.remote.requests)

    def test_other_group_pending_code_does_not_block_legacy_or_selected_peer(self):
        robot, wire = self.connect(snapshot=status())
        robot.配对码(KEY, index=16)
        robot.ip16("192.168.1.60")
        with robot.从机() as node: node.led.off()  # No group 1: legacy active peer.
        robot.NOW(status()["peer"], index=3)
        with robot.从机(3) as node: node.led.off()

    def test_active_node_keeps_single_owner_and_rejects_all_preset_mutations(self):
        robot, wire = self.connect()
        with robot.从机() as node:
            node.led.off()
            before = len(wire.requests)
            for action in (lambda: robot.NOW(OTHER_MAC), lambda: robot.ip3("192.168.1.30"),
                           robot.pairing_code, lambda: robot.pairing_code(KEY), robot.pair, robot.从机):
                with self.assertRaises(ValueError): action()
            self.assertEqual(robot.ip3(), "")
            self.assertEqual(len(wire.requests), before)

    def test_save_errors_consume_only_selected_code_and_never_resend_or_control(self):
        for failure in ("device", "timeout", "protocol", "transport"):
            def fail(request, result):
                if request["op"] == "wireless.configure":
                    if failure == "device": return response(request, code="STORAGE_ERROR", message="save refused")
                    if failure == "timeout": return None
                    if failure == "protocol": result["data"] = dict(saved=False)
                    if failure == "transport": raise OSError("unplugged")
                return result
            robot, wire = self.connect(extra=fail)
            robot.NOW(OTHER_MAC, index=3)
            robot.pairing_code(KEY, index=3)
            robot.pairing_code("f" * 32, index=16)
            expected = {"device": DeviceError, "timeout": RequestTimeout,
                        "protocol": ProtocolError, "transport": ConnectionLostError}[failure]
            with self.assertRaises(expected): robot.pair(3)
            self.assertNotIn(KEY, repr(vars(robot.wireless)))
            self.assertEqual(robot.配对码(index=16), "f" * 32)
            before = len(wire.requests)
            with self.assertRaises(ValueError): robot.pair(3)
            with self.assertRaises(ValueError): robot.从机()
            self.assertEqual(len(wire.requests), before)
            self.assertEqual(sum(r["op"] == "wireless.configure" for r in wire.requests), 1)

    def test_direct_configure_uses_only_explicit_values_and_keeps_existing_contract(self):
        robot, wire = self.connect()
        robot.NOW(OTHER_MAC, index=3)
        robot.pairing_code(KEY, index=3)
        result = robot.wireless.configure(mode="lan", peer="192.168.1.50", key="f" * 32, port=9000)
        self.assertEqual(result, dict(saved=True, reboot_required=True))
        self.assertEqual(wire.requests[-1]["args"],
                         dict(mode="lan", peer="192.168.1.50", key="f" * 32, channel=6, port=9000))
        self.assertEqual(robot.配对码(index=3), KEY)

    def test_close_and_restore_disconnect_erase_all_codes_and_presets(self):
        for ending in ("close", "restore", "restore_timeout"):
            def fail(request, result):
                return None if ending == "restore_timeout" and request["op"] == "device.restore_defaults" else result
            robot, _ = self.connect(extra=fail)
            robot.NOW(OTHER_MAC)
            robot.ip16("192.168.1.60")
            robot.pairing_code(KEY)
            if ending == "close": robot.close()
            elif ending == "restore": robot.restore_defaults()
            else:
                with self.assertRaises(RequestTimeout): robot.restore_defaults()
            self.assertNotIn(KEY, repr(vars(robot.wireless)))
            self.assertNotIn("192.168.1.60", repr(vars(robot.wireless)))
            for action in (robot.mac, robot.ip, robot.ip1, robot.pairing_code, robot.pair):
                with self.assertRaises(ConnectionLostError): action()

    def test_concurrent_saves_send_only_one_application(self):
        robot, wire = self.connect()
        robot.NOW(OTHER_MAC)
        robot.pairing_code(KEY)
        barrier = threading.Barrier(3)
        outcomes = []
        def save():
            barrier.wait()
            try: outcomes.append(robot.pair())
            except ValueError: outcomes.append("blocked")
        workers = [threading.Thread(target=save, daemon=True) for _ in range(2)]
        for worker in workers: worker.start()
        barrier.wait()
        for worker in workers: worker.join(1)
        self.assertFalse(any(worker.is_alive() for worker in workers))
        self.assertCountEqual(outcomes, [dict(saved=True, reboot_required=True), "blocked"])
        self.assertEqual(sum(r["op"] == "wireless.configure" for r in wire.requests), 1)

    def test_restore_cleanup_does_not_invert_parent_and_wireless_locks(self):
        restoring, finish_restore, pairing = threading.Event(), threading.Event(), threading.Event()
        def delayed(request, result):
            if request["op"] == "device.restore_defaults":
                restoring.set()
                if not finish_restore.wait(1): raise AssertionError("restore was not released")
            return result
        robot, wire = self.connect(extra=delayed)
        robot.NOW(OTHER_MAC)
        robot.pairing_code(KEY)
        errors = []
        original = robot.wireless.configure
        def marked(**options):
            pairing.set()
            return original(**options)
        def run(action):
            try: action()
            except BaseException as error: errors.append(error)
        restore = threading.Thread(target=run, args=(robot.restore_defaults,), daemon=True)
        pair = threading.Thread(target=run, args=(robot.pair,), daemon=True)
        with patch.object(robot.wireless, "configure", side_effect=marked):
            restore.start()
            self.assertTrue(restoring.wait(.5))
            pair.start()
            self.assertTrue(pairing.wait(.5))
            finish_restore.set()
            restore.join(1)
            pair.join(1)
        self.assertFalse(restore.is_alive() or pair.is_alive(), "parent/wireless lock inversion")
        self.assertTrue(wire.closed)
        self.assertNotIn(KEY, repr(vars(robot.wireless)))
        self.assertFalse(any(r["op"] == "wireless.configure" for r in wire.requests))
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ConnectionLostError)


if __name__ == "__main__":
    unittest.main()
