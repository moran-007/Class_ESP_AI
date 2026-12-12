"""Unified role and duplex contracts; synthetic replies are not hardware proof."""

import copy
import json
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from ai_robot import DeviceError, ProtocolError, RequestTimeout, Robot, UnsupportedCapability
from test_sdk import response
from test_wireless import KEY, MAC, WirelessWire, status
from test_wireless_examples import example


CAPABILITIES = dict(wireless_unified=True, wireless_runtime_role=True,
                    wireless_bidirectional=True, wireless_events=True)


class DistributedWire(WirelessWire):
    def __init__(self, *, role="master", caps=None, extra=None, events=None):
        self.events = [] if events is None else events
        self.saved_role = role

        def mutate(request, reply):
            op, args = request["op"], request["args"]
            if op == "device.info":
                reply["data"]["capabilities"].update(CAPABILITIES if caps is None else caps)
            elif op == "wireless.configure":
                self.saved_role = args.get("role", self.saved_role)
            elif op in ("wireless.role.set", "wireless.apply"):
                if not self.maintenance:
                    return response(request, code="MAINTENANCE_REQUIRED", message="enter maintenance")
                self.saved_role = args.get("role", self.saved_role)
                self.snapshot["role"] = self.saved_role
                reply["data"] = dict(applied=True, reboot_required=False, role=self.saved_role)
                if op == "wireless.role.set": reply["data"]["saved"] = True
            elif op == "wireless.emit":
                reply["data"] = dict(sent=True, sequence=1, delivery="unconfirmed", physical_verified=False)
            elif op == "wireless.events":
                reply["data"] = dict(events=copy.deepcopy(self.events[:args["limit"]]),
                                     dropped=0, physical_verified=False)
            return extra(request, reply) if extra is not None else reply

        super().__init__(snapshot=status(role=role), outer_mutate=mutate)


class DistributedWirelessTests(unittest.TestCase):
    def connect(self, wire=None, **options):
        wire = wire or DistributedWire()
        robot = Robot(transport=wire, timeout=.03, heartbeat_interval=None, **options)
        self.addCleanup(robot.close)
        return robot, wire

    def stage(self, robot):
        robot.NOW(MAC)
        robot.pairing_code(KEY)
        robot.ip16("192.168.1.60")
        robot.pairing_code("f" * 32, index=16)

    def test_role_set_is_explicit_local_maintenance_and_does_not_restart_usb(self):
        robot, wire = self.connect()
        with self.assertRaises(DeviceError) as error: robot.wireless.set_role("slave")
        self.assertEqual(error.exception.code, "MAINTENANCE_REQUIRED")
        self.assertNotIn("maintenance.enter", [r["op"] for r in wire.requests])
        robot.maintenance.enter()
        expected = dict(saved=True, applied=True, reboot_required=False, role="slave")
        self.assertEqual(robot.wireless.set_role("slave"), expected)
        self.assertEqual(wire.requests[-1]["args"], {"role": "slave"})
        self.assertFalse(wire.closed)
        self.assertFalse(wire.remote.requests)
        self.assertTrue(wire.maintenance)
        self.assertEqual(robot.wireless.status()["role"], "slave")

    def test_pair_optional_role_is_sent_only_when_explicit_and_aliases_agree(self):
        for role in (None, "master", "slave", "off"):
            robot, wire = self.connect()
            self.stage(robot)
            robot.配对(role=role)
            args = wire.requests[-1]["args"]
            self.assertEqual(args.get("role"), role)
            self.assertEqual("role" in args, role is not None)
            self.assertEqual(robot.配对码(index=16), "f" * 32)
        robot, wire = self.connect(WirelessWire())
        self.stage(robot)
        before = len(wire.requests)
        with self.assertRaises(UnsupportedCapability): robot.pair(role="master")
        self.assertEqual(len(wire.requests), before)
        self.assertFalse(robot.wireless._pending_reset)
        self.assertEqual(robot.pairing_code(), KEY)

    def test_configure_legacy_wire_and_explicit_role_keep_saved_reset_contract(self):
        for role in (None, "slave"):
            robot, wire = self.connect()
            self.assertEqual(robot.wireless.configure(mode="espnow", peer=MAC, key=KEY, role=role),
                             dict(saved=True, reboot_required=True))
            self.assertEqual("role" in wire.requests[-1]["args"], role is not None)
            self.assertEqual(wire.requests[-1]["args"].get("role"), role)

    def test_successful_apply_or_role_set_clears_only_reset_guard_and_preserves_presets(self):
        for action in (lambda w: w.apply(), lambda w: w.set_role("slave")):
            robot, wire = self.connect()
            self.stage(robot)
            robot.pair(role="master")
            self.assertTrue(robot.wireless._pending_reset)
            before = copy.deepcopy(robot.wireless._presets)
            robot.maintenance.enter()
            result = action(robot.wireless)
            self.assertFalse(result["reboot_required"])
            self.assertFalse(robot.wireless._pending_reset)
            self.assertEqual(robot.wireless._presets, before)
            self.assertEqual(robot.ip16(), "192.168.1.60")
            self.assertEqual(robot.pairing_code(index=16), "f" * 32)
            wire.snapshot["peer"] = MAC
            with robot.从机() as node: self.assertIsInstance(node.get_info(), dict)

    def test_failed_or_unknown_apply_never_clears_guard_or_retries(self):
        for op in ("wireless.apply", "wireless.role.set"):
            for failure, expected in (("device", DeviceError), ("timeout", RequestTimeout),
                                      ("protocol", ProtocolError)):
                def reject(request, reply):
                    if request["op"] == op:
                        if failure == "device": return response(request, code="STORAGE_ERROR", message="save failed")
                        if failure == "timeout": return None
                        reply["data"]["reboot_required"] = True
                    return reply
                robot, wire = self.connect(DistributedWire(extra=reject))
                self.stage(robot)
                robot.pair()
                robot.maintenance.enter()
                before = copy.deepcopy(robot.wireless._presets)
                action = robot.wireless.apply if op == "wireless.apply" else lambda: robot.wireless.set_role("slave")
                with self.assertRaises(expected): action()
                self.assertTrue(robot.wireless._pending_reset)
                self.assertEqual(robot.wireless._presets, before)
                self.assertEqual(sum(r["op"] == op for r in wire.requests), 1)

    def test_active_node_blocks_role_and_apply_before_io(self):
        robot, wire = self.connect()
        with robot.wireless.node():
            before = len(wire.requests)
            for action in (robot.wireless.apply, lambda: robot.wireless.set_role("off")):
                with self.assertRaises(ValueError): action()
            self.assertEqual(len(wire.requests), before)

    def test_legacy_missing_caps_read_only_and_bad_roles_reject_before_io(self):
        for caps, read_only in (({}, False), (CAPABILITIES, True)):
            robot, wire = self.connect(DistributedWire(caps=caps), read_only=read_only)
            before = len(wire.requests)
            for action in (robot.wireless.apply, lambda: robot.wireless.set_role("master"),
                           lambda: robot.wireless.emit("lesson.message"),
                           lambda: robot.wireless.request("device.info")):
                with self.assertRaises(UnsupportedCapability): action()
            self.assertEqual(len(wire.requests), before)
        robot, wire = self.connect()
        for role in ("", "MASTER", "disabled", 1, True, [], {}):
            before = len(wire.requests)
            for action in (lambda: robot.wireless.set_role(role),
                           lambda: robot.wireless.configure(mode="espnow", peer=MAC, key=KEY, role=role)):
                with self.assertRaises(ValueError): action()
            self.assertEqual(len(wire.requests), before)

    def test_bidirectional_node_allows_master_and_slave_but_never_off(self):
        for role in ("master", "slave"):
            robot, wire = self.connect(DistributedWire(role=role))
            with robot.wireless.node() as node: self.assertIsInstance(node.get_status(), dict)
            self.assertEqual(wire.remote.requests[-1]["op"], "session.close")
        for caps in ({}, dict(wireless_bidirectional=1)):
            robot, wire = self.connect(DistributedWire(role="slave", caps=caps))
            with self.assertRaises(UnsupportedCapability): robot.wireless.node()
            self.assertFalse(wire.remote.requests)
        robot, wire = self.connect(DistributedWire(role="off"))
        with self.assertRaises(UnsupportedCapability): robot.wireless.node()
        self.assertFalse(wire.remote.requests)

    def test_request_uses_unique_sessionless_frames_without_remote_session_or_timeout_change(self):
        robot, wire = self.connect(DistributedWire(role="slave"))
        original_timeout = robot._timeout
        for _ in range(2): self.assertIsInstance(robot.wireless.request("device.info"), dict)
        self.assertEqual(robot._timeout, original_timeout)
        self.assertEqual([r["op"] for r in wire.remote.requests], ["device.info", "device.info"])
        self.assertEqual({r["session_id"] for r in wire.remote.requests}, {""})
        ids = [r["request_id"] for r in wire.remote.requests]
        self.assertEqual(len(set(ids)), 2)
        self.assertTrue(all(isinstance(value, str) and 0 < len(value) <= 40 for value in ids))

    def test_request_returns_structured_remote_rejection_without_replay(self):
        def reject(request, reply):
            if request["op"] == "wireless.request":
                inner = request["args"]["request"]
                reply["data"]["response"] = response(inner, code="SESSION_REQUIRED", message="control needs lease")
            return reply
        robot, wire = self.connect(DistributedWire(extra=reject))
        with self.assertRaises(DeviceError) as error: robot.wireless.request("gpio.write", {"pin": 1, "value": 1})
        self.assertEqual(error.exception.code, "SESSION_REQUIRED")
        self.assertEqual(error.exception.request_id, wire.remote.requests[-1]["request_id"])
        self.assertEqual(len(wire.remote.requests), 1)

    def test_request_rejects_malformed_nested_responses(self):
        for field, value in (("kind", "event"), ("protocol_version", True), ("protocol_version", 2),
                             ("request_id", "wrong"), ("ok", 1), ("code", None),
                             ("code", "OTHER"), ("data", [])):
            def corrupt(request, reply):
                if request["op"] == "wireless.request": reply["data"]["response"][field] = value
                return reply
            robot, wire = self.connect(DistributedWire(extra=corrupt))
            with self.assertRaises(ProtocolError): robot.wireless.request("device.info")
            self.assertEqual(len(wire.remote.requests), 1)

    def test_request_allowlist_arguments_and_outer_timeout_do_not_replay(self):
        robot, wire = self.connect()
        before = len(wire.requests)
        for op, args in (("device.restore_defaults", {}), ("wireless.emit", {}), ([], {}),
                         ("device.info", []), ("device.info", "bad")):
            with self.assertRaises((ValueError, UnsupportedCapability)): robot.wireless.request(op, args)
        self.assertEqual(len(wire.requests), before)
        def drop(request, reply): return None if request["op"] == "wireless.request" else reply
        wire.outer_mutate = drop
        with self.assertRaises(RequestTimeout): robot.wireless.request("device.status")
        self.assertEqual(sum(r["op"] == "wireless.request" for r in wire.requests), 1)

    def test_emit_utf8_object_and_unconfirmed_response(self):
        robot, wire = self.connect()
        self.assertEqual(robot.wireless.emit("lesson.message", {"text": "你好"}),
                         dict(sent=True, sequence=1, delivery="unconfirmed", physical_verified=False))
        self.assertEqual(wire.requests[-1]["args"], {"name": "lesson.message", "data": {"text": "你好"}})
        robot.wireless.emit("a")
        self.assertEqual(wire.requests[-1]["args"]["data"], {})
        robot.wireless.emit("a", {"t": "中" * 125})  # 383 compact UTF8 bytes.
        before = len(wire.requests)
        for name, data in (("中文", {}), ("1bad", {}), ("a" * 33, {}), ("a/b", {}),
                           ("", {}), (None, {}), ("a", []), ("a", "bad"),
                           ("a", {"t": "中" * 126}), ("a", {"v": float("nan")}),
                           ("a", {"v": object()}), ("a", {"v": "\ud800"})):
            with self.assertRaises(ValueError): robot.wireless.emit(name, data)
        self.assertEqual(len(wire.requests), before)

    def test_emit_rejects_invented_delivery_or_physical_success(self):
        for field, value in (("sent", False), ("sequence", True), ("sequence", 0),
                             ("delivery", "confirmed"), ("physical_verified", True)):
            def corrupt(request, reply):
                if request["op"] == "wireless.emit": reply["data"][field] = value
                return reply
            robot, wire = self.connect(DistributedWire(extra=corrupt))
            with self.assertRaises(ProtocolError): robot.wireless.emit("lesson.message")
            self.assertEqual(sum(r["op"] == "wireless.emit" for r in wire.requests), 1)

    def test_events_are_bounded_polling_available_without_local_session(self):
        event = dict(name="lesson.message", data={"from": "slave"}, source="slave", sequence=4)
        robot, wire = self.connect(DistributedWire(events=[event]), read_only=True)
        self.assertEqual(robot.wireless.events(), dict(events=[event], dropped=0, physical_verified=False))
        self.assertEqual(wire.requests[-1]["args"], {"limit": 4})
        self.assertNotIn("session.open", [r["op"] for r in wire.requests])
        before = len(wire.requests)
        for limit in (0, 5, True, 1.0, "1", None):
            with self.assertRaises(ValueError): robot.wireless.events(limit)
        self.assertEqual(len(wire.requests), before)

    def test_events_reject_malformed_or_over_limit_inboxes_and_false_physical_claims(self):
        event = dict(name="link.connected", data={}, source="master", sequence=1)
        bad_results = [dict(events=[event] * 5, dropped=0, physical_verified=False),
                       dict(events=[event] * 2, dropped=0, physical_verified=False),
                       dict(events=[], dropped=True, physical_verified=False),
                       dict(events=[], dropped=-1, physical_verified=False),
                       dict(events=[], dropped=0, physical_verified=True)]
        for field, value in (("name", "bad name"), ("data", []), ("source", None),
                             ("sequence", True), ("sequence", 0)):
            bad_results.append(dict(events=[dict(event, **{field: value})], dropped=0, physical_verified=False))
        for result in bad_results:
            def corrupt(request, reply):
                if request["op"] == "wireless.events": reply["data"] = result
                return reply
            robot, _ = self.connect(DistributedWire(extra=corrupt))
            with self.assertRaises(ProtocolError): robot.wireless.events(limit=1)


class DistributedExampleTests(unittest.TestCase):
    """Run new classroom scripts through the same SDK framing as legacy ones."""

    def run_example(self, number, wires, **arguments):
        module, output, wires = example(number), StringIO(), iter(wires)
        def connect(*args, **options):
            return Robot(transport=next(wires), heartbeat_interval=None, **options)
        with patch.object(module, "Robot", side_effect=connect), \
                patch.object(Robot, "wait"), redirect_stdout(output):
            result = module.main(**arguments)
        return result, output.getvalue()

    def test_roles_example_reuses_saved_pairing_and_closes_usb_without_outputs(self):
        master, slave = DistributedWire(role="slave"), DistributedWire(role="master")
        results, text = self.run_example(42, [master, slave])
        self.assertEqual(results["master"]["role"], "master")
        self.assertEqual(results["slave"]["role"], "slave")
        self.assertIn("无需 RESET", text)
        for wire, role in ((master, "master"), (slave, "slave")):
            ops = [r["op"] for r in wire.requests]
            self.assertLess(ops.index("maintenance.enter"), ops.index("wireless.role.set"))
            self.assertLess(ops.index("wireless.role.set"), ops.index("maintenance.exit"))
            self.assertEqual(next(r["args"] for r in wire.requests if r["op"] == "wireless.role.set"), {"role": role})
            self.assertFalse(any(op.startswith(("display.", "led.", "gpio.", "config."))
                                 or op == "wireless.configure" for op in ops))
            self.assertTrue(wire.closed)

    def test_roles_example_unpaired_board_has_guidance_and_never_clears_config(self):
        first, second = DistributedWire(), DistributedWire(role="off")
        second.snapshot["configured"] = False
        with self.assertRaisesRegex(RuntimeError, "33.*39"):
            self.run_example(42, [first, second])
        for wire in (first, second):
            self.assertFalse(any(r["op"] in ("wireless.configure", "wireless.role.set", "config.apply")
                                 for r in wire.requests))
            self.assertTrue(wire.closed)

    def test_duplex_example_queries_both_while_usb_active_filters_events_and_closes(self):
        master = DistributedWire(events=[dict(name="link.connected", data={}, source="slave", sequence=1),
                                         dict(name="lesson.message", data={"from": "slave"}, source="slave", sequence=2)])
        slave = DistributedWire(role="slave", events=[dict(name="lesson.message", data={"from": "master"}, source="master", sequence=1)])
        result, text = self.run_example(43, [master, slave])
        self.assertTrue(result["master"] and result["slave"])
        self.assertIn("不等于实物确认", text)
        for wire in (master, slave):
            self.assertEqual([r["op"] for r in wire.remote.requests], ["device.info"])
            self.assertEqual(wire.remote.requests[0]["session_id"], "")
            self.assertEqual(sum(r["op"] == "wireless.emit" for r in wire.requests), 1)
            self.assertEqual(wire.requests[-1]["op"], "session.close")
            self.assertTrue(wire.closed)

    def test_newcap_pairing_examples_include_roles_and_keep_legacy_reset_save(self):
        for number in (34, 38, 39):
            master, slave = DistributedWire(role="off"), DistributedWire(role="off")
            if number == 39:
                master.snapshot["mode"] = slave.snapshot["mode"] = "off"
            def wifi(request, reply):
                if request["op"] == "device.info": reply["data"]["capabilities"]["wifi_provisioning"] = True
                if request["op"] == "wifi.status": reply["data"] = dict(state="connected", ip="192.168.1.10")
                return reply
            original_master, original_slave = master.outer_mutate, slave.outer_mutate
            master.outer_mutate = lambda req, reply: wifi(req, original_master(req, reply))
            slave.outer_mutate = lambda req, reply: wifi(req, original_slave(req, reply))
            _, text = self.run_example(number, [master, slave])
            for wire, role in ((master, "master"), (slave, "slave")):
                args = next(r["args"] for r in wire.requests if r["op"] == "wireless.configure")
                self.assertEqual(args["role"], role)
                self.assertTrue(wire.closed)
            self.assertIn("RESET", text)


if __name__ == "__main__":
    unittest.main()
