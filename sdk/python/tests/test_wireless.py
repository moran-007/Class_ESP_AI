"""Wireless SDK contracts; the protocol emulator is not physical verification."""

import copy
import json
import threading
import time
import unittest
from unittest.mock import patch

from ai_robot import (
    ConnectionLostError, DeviceError, ProtocolError, RequestTimeout,
    Robot, UnsupportedCapability,
)
from test_sdk import ScriptTransport, response


KEY = "0123456789abcdef0123456789abcdef"
MAC = "02:11:22:33:44:55"


def status(**updates):
    result = dict(role="master", mode="espnow", configured=True, ready=True,
                  mac=MAC, peer="02:aa:bb:cc:dd:ee", channel=6, port=8765,
                  ip="", error="", physical_verified=False)
    result.update(updates)
    return result


class WirelessWire(ScriptTransport):
    def __init__(self, *, capability=True, snapshot=None, outer_mutate=None,
                 remote_mutate=None):
        self.snapshot = status() if snapshot is None else snapshot
        self.outer_mutate = outer_mutate
        self.remote = ScriptTransport(mutate=remote_mutate)
        self.order = []

        def mutate(request, result):
            self.order.append(("parent", request["op"]))
            if request["op"] == "device.info":
                result["data"]["capabilities"]["wireless_bridge"] = capability
            elif request["op"] == "wireless.status":
                result["data"] = copy.deepcopy(self.snapshot)
            elif request["op"] == "wireless.configure":
                result["data"] = dict(saved=True, reboot_required=True)
            elif request["op"] == "wireless.request":
                inner = request["args"]["request"]
                self.order.append(("remote", inner["op"]))
                self.remote.write(json.dumps(inner).encode() + b"\n")
                result["data"] = {"response": json.loads(self.remote.buffer)}
                self.remote.buffer.clear()
            if self.outer_mutate is not None:
                result = self.outer_mutate(request, result)
            return result

        super().__init__(mutate=mutate)


class WirelessSDKTests(unittest.TestCase):
    def test_remote_builtin_led_uses_the_existing_led_api_without_local_output(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            node.led.set(red=0, green=8, blue=0)
            node.led.off()
            self.assertEqual([(r["op"], r["args"]) for r in wire.remote.requests
                              if r["op"].startswith("led.")],
                             [("led.set", dict(red=0, green=8, blue=0)), ("led.off", {})])
            self.assertFalse(any(r["op"].startswith("led.") for r in wire.requests))
            before = len(wire.remote.requests)
            with self.assertRaises(ValueError):
                node.led.set(red=33, green=0, blue=0)
            self.assertEqual(len(wire.remote.requests), before)

    def connect(self, wire=None, **options):
        wire = wire or WirelessWire()
        robot = Robot(transport=wire, heartbeat_interval=None, timeout=0.04, **options)
        self.addCleanup(robot.close)
        return robot, wire

    def test_status_is_available_without_acquiring_control(self):
        robot, wire = self.connect(read_only=True)
        self.assertEqual(robot.wireless.status(), status())
        self.assertEqual([item["op"] for item in wire.requests],
                         ["device.info", "wireless.status"])
        with self.assertRaises(UnsupportedCapability): robot.wireless.node()

    def test_old_firmware_rejects_operations_before_io(self):
        for capability in (False, None, 1):
            robot, wire = self.connect(WirelessWire(capability=capability))
            before = len(wire.requests)
            for operation in (robot.wireless.status, robot.wireless.node,
                              lambda: robot.wireless.configure(mode="espnow", peer=MAC, key=KEY)):
                with self.assertRaises(UnsupportedCapability): operation()
            self.assertEqual(len(wire.requests), before)

    def test_configure_saves_only_and_keeps_usb_open(self):
        robot, wire = self.connect()
        for mode, peer in (("espnow", MAC), ("lan", "192.168.1.22")):
            result = robot.wireless.configure(mode=mode, peer=peer, key=KEY)
            self.assertEqual(result, dict(saved=True, reboot_required=True))
            self.assertEqual(wire.requests[-1]["op"], "wireless.configure")
            self.assertEqual(wire.requests[-1]["args"],
                             dict(mode=mode, peer=peer, key=KEY, channel=6, port=8765))
            self.assertFalse(wire.closed)
            self.assertNotIn(KEY, repr(robot.wireless))
        robot.get_status()

    def test_bad_configuration_never_sends_or_echoes_key(self):
        robot, wire = self.connect()
        defaults = dict(mode="espnow", peer=MAC, key=KEY)
        invalid = ({"mode": "udp"}, {"mode": None}, {"peer": "bad"},
                   {"peer": "ff:ff:ff:ff:ff:ff"}, {"peer": "01:11:22:33:44:55"},
                   {"key": "sensitive-invalid-key"}, {"key": None},
                   {"channel": True}, {"channel": 0}, {"channel": 14},
                   {"port": True}, {"port": 0}, {"port": 1023}, {"port": 65536},
                   {"mode": "lan", "peer": "0.0.0.0"},
                   {"mode": "lan", "peer": "0.1.2.3"},
                   {"mode": "lan", "peer": "127.0.0.1"},
                   {"mode": "lan", "peer": "255.255.255.255"},
                   {"mode": "lan", "peer": "224.0.0.1"},
                   {"mode": "lan", "peer": "240.0.0.1"},
                   {"mode": "lan", "peer": "192.168.1.0"},
                   {"mode": "lan", "peer": "192.168.1.255"},
                   {"mode": "lan", "peer": "192.168.01.22"},
                   {"mode": "lan", "peer": "192.168.1.22:8765"})
        for updates in invalid:
            with self.subTest(updates=updates):
                before = len(wire.requests)
                with self.assertRaises(ValueError) as raised:
                    robot.wireless.configure(**dict(defaults, **updates))
                self.assertNotIn("sensitive-invalid-key", str(raised.exception))
                self.assertEqual(len(wire.requests), before)

    def test_status_allows_unconfigured_and_future_fields_but_requires_honest_verification(self):
        robot, _ = self.connect(WirelessWire(snapshot=status(mode="off", configured=False,
                                                           ready=False, peer="", future=1)))
        self.assertEqual(robot.wireless.status()["future"], 1)
        for bad in (True, 0, None):
            robot, _ = self.connect(WirelessWire(snapshot=status(physical_verified=bad)))
            with self.assertRaises(ProtocolError): robot.wireless.status()

    def test_node_requires_ready_master_and_mutable_parent(self):
        for updates in ({"role": "slave"}, {"role": "disabled"},
                        {"configured": False}, {"ready": False}):
            robot, wire = self.connect(WirelessWire(snapshot=status(**updates)))
            with self.assertRaises(UnsupportedCapability): robot.wireless.node()
            self.assertEqual(len(wire.remote.requests), 0)

    def test_tunnel_uses_independent_session_and_same_pin_api_for_both_modes(self):
        for mode in ("espnow", "lan"):
            robot, wire = self.connect(WirelessWire(snapshot=status(mode=mode)))
            with robot.wireless.node() as node:
                node.digital.set(12, "output")
                node.digital.write(12, 1)
                self.assertEqual(node.digital.read(12), 1)
                node.analog.set(1)
                self.assertEqual(node.adc.read(1), 2048)
                node.pwm.set(17)
                self.assertEqual(node.pwm.write(17, 25)["duty"], 25)
                self.assertEqual(node.get_info()["boot_id"], "boot-a")
                self.assertTrue(node.get_status()["session_active"])
                self.assertEqual(node.list_pins()[0]["pin"], 12)
                node.stop()
                self.assertFalse(hasattr(node, "servo"))
                self.assertFalse(hasattr(node, "program"))
                self.assertFalse(hasattr(node, "wireless"))
            sessions = {item["session_id"] for item in wire.remote.requests}
            self.assertEqual(len(sessions), 1)
            self.assertNotIn(robot._session, sessions)
            self.assertEqual(wire.remote.requests[-1]["op"], "session.close")
            self.assertFalse(wire.remote.closed)  # Tunnel owns no second serial port.

    def test_local_io_rejection_keeps_the_wireless_node_alive(self):
        def advertise_local_io(request, result):
            if request["op"] == "device.info":
                result["data"]["capabilities"].update(gpio_input_events=True, adc_sampling=True)
            return result

        robot, wire = self.connect(WirelessWire(remote_mutate=advertise_local_io))
        with robot.wireless.node() as node:
            for operation in (lambda: node.digital.edges(4), lambda: node.digital.pulse_in(4),
                              lambda: node.analog.read_mv(4)):
                with self.assertRaises(UnsupportedCapability):
                    operation()
            node.digital.set(12, "output")
            node.digital.write(12, 1)
            self.assertEqual(node.digital.read(12), 1)
            self.assertFalse({"gpio.edges", "gpio.pulse_in", "adc.read_mv"} &
                             {request["op"] for request in wire.remote.requests})

    def test_only_one_node_can_own_the_peer_until_closed(self):
        robot, _ = self.connect()
        first = robot.wireless.node()
        with self.assertRaises(ValueError): robot.wireless.node()
        with self.assertRaises(ValueError):
            robot.wireless.configure(mode="espnow", peer=MAC, key=KEY)
        first.close()
        first.close()
        with robot.wireless.node() as second:
            self.assertIsNot(first, second)

    def test_remote_error_and_unknown_action_result_are_never_retried(self):
        def reject(request, result):
            if request["op"] == "gpio.write":
                return response(request, code="PIN_RESERVED", message="remote pin reserved")
            return result
        robot, wire = self.connect(WirelessWire(remote_mutate=reject))
        with robot.wireless.node() as node:
            with self.assertRaises(DeviceError) as raised: node.gpio.write(19, 1)
            self.assertEqual(raised.exception.code, "PIN_RESERVED")
            self.assertEqual(sum(item["op"] == "gpio.write" for item in wire.remote.requests), 1)
            def timeout(request, result):
                if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "gpio.write":
                    return response(request, code="DEVICE_TIMEOUT", message="result unknown; do not retry")
                return result
            wire.outer_mutate = timeout
            with self.assertRaises(DeviceError) as raised: node.gpio.write(12, 1)
            self.assertEqual(raised.exception.code, "DEVICE_TIMEOUT")
            self.assertIn("unknown", str(raised.exception))
            self.assertEqual(sum(item["op"] == "gpio.write" for item in wire.remote.requests), 2)

    def test_parent_usb_timeout_is_not_retried(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            def drop(request, result):
                return None if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "gpio.write" else result
            wire.outer_mutate = drop
            with self.assertRaises(RequestTimeout): node.gpio.write(12, 1)
            self.assertEqual(sum(item["op"] == "gpio.write" for item in wire.remote.requests), 1)

    def test_malformed_tunnel_reply_fails_before_waiting_for_inner_timeout(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            def corrupt(request, result):
                if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "gpio.read":
                    result["data"] = {"response": {"request_id": "wrong"}}
                return result
            wire.outer_mutate = corrupt
            started = time.monotonic()
            with self.assertRaises(ProtocolError): node.gpio.read(12)
            self.assertLess(time.monotonic() - started, 0.5)

    def test_parent_closes_child_before_usb_session_and_stops_child_heartbeat(self):
        robot, wire = self.connect()
        node = robot.wireless.node()
        child = node._robot
        self.assertIsNotNone(child._thread)
        robot.close()
        self.assertTrue(child._closed)
        self.assertFalse(child._thread.is_alive())
        self.assertEqual(wire.order[-3:], [("parent", "wireless.request"),
                                         ("remote", "session.close"),
                                         ("parent", "session.close")])
        with self.assertRaises(ConnectionLostError): node.gpio.write(12, 1)
        with self.assertRaises(ConnectionLostError): robot.wireless.node()

    def test_child_close_error_still_closes_parent(self):
        def fail_close(request, result):
            return response(request, code="HARDWARE_ERROR", message="remote release failed") if request["op"] == "session.close" else result
        robot, wire = self.connect(WirelessWire(remote_mutate=fail_close))
        node = robot.wireless.node()
        with self.assertRaises(DeviceError) as raised: robot.close()
        self.assertEqual(raised.exception.code, "HARDWARE_ERROR")
        self.assertTrue(wire.closed)
        self.assertFalse(node._robot._thread.is_alive())
        self.assertEqual(wire.order[-1], ("parent", "session.close"))

    def test_body_error_survives_child_close_error(self):
        def fail_close(request, result):
            return response(request, code="HARDWARE_ERROR") if request["op"] == "session.close" else result
        wire = WirelessWire(remote_mutate=fail_close)
        with self.assertRaisesRegex(ValueError, "learner error"):
            with Robot(transport=wire, heartbeat_interval=None) as robot:
                robot.wireless.node()
                raise ValueError("learner error")
        self.assertTrue(wire.closed)

    def test_failed_parent_still_ends_child_locally(self):
        robot, wire = self.connect()
        node = robot.wireless.node()
        robot._fault = OSError("unplugged")
        robot.close()
        self.assertTrue(wire.closed)
        self.assertTrue(node._robot._closed)
        self.assertFalse(node._robot._thread.is_alive())

    def test_child_has_its_own_heartbeat_and_close_waits_without_parent_lock(self):
        with patch("ai_robot.wireless._HEARTBEAT_INTERVAL", 0.02):
            robot, wire = self.connect()
            node = robot.wireless.node()
        deadline = time.monotonic() + 0.5
        while not any(item["op"] == "session.heartbeat" for item in wire.remote.requests):
            if time.monotonic() >= deadline: self.fail("remote heartbeat did not run")
            time.sleep(0.005)
        robot.close()
        self.assertFalse(node._robot._thread.is_alive())

    def test_parent_close_during_remote_request_does_not_deadlock(self):
        entered, release = threading.Event(), threading.Event()
        robot, wire = self.connect()
        node = robot.wireless.node()
        errors = []
        def block(request, result):
            if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "gpio.write":
                entered.set()
                release.wait(0.5)
            return result
        wire.outer_mutate = block
        def run(action):
            try: action()
            except BaseException as error: errors.append(error)
        action = threading.Thread(target=run, args=(lambda: node.gpio.write(12, 1),))
        closer = threading.Thread(target=run, args=(robot.close,))
        action.start()
        self.assertTrue(entered.wait(0.5))
        closer.start()
        release.set()
        action.join(1)
        closer.join(1)
        self.assertFalse(action.is_alive())
        self.assertFalse(closer.is_alive())
        self.assertEqual(errors, [])
        self.assertTrue(wire.closed)


if __name__ == "__main__":
    unittest.main()
