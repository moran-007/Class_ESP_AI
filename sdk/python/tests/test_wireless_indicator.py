"""Local indicator configuration contracts, without GPIO or optical verification."""

import copy
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from ai_robot import (
    ConnectionLostError, DeviceError, ProtocolError, RequestTimeout,
    Robot, UnsupportedCapability,
)
from ai_robot.wireless import _TunnelTransport
from test_sdk import response
from test_wireless import KEY, MAC, WirelessWire, status


_ABSENT = object()
OP = "wireless.indicator.configure"


class IndicatorWire(WirelessWire):
    def __init__(self, *, capability=True, colors_capability=True, role="master", failure=None):
        self.indicator = dict(mode="off", pin=-1, brightness=8, state="off",
                              owner="", error="", physical_verified=False)

        def mutate(request, reply):
            if request["op"] == "device.info":
                if capability is not _ABSENT:
                    reply["data"]["capabilities"]["wireless_indicator"] = capability
                if colors_capability is not _ABSENT:
                    reply["data"]["capabilities"]["wireless_indicator_colors"] = colors_capability
            elif request["op"] == "wireless.status":
                reply["data"].update(indicator=copy.deepcopy(self.indicator),
                                     peer_connected=False, presence_error="", traffic=False)
            elif request["op"] == OP:
                if not self.maintenance:
                    return response(request, code="MAINTENANCE_REQUIRED")
                self.indicator.update(request["args"])
                reply["data"] = dict(saved=True, reboot_required=False,
                                     indicator=copy.deepcopy(self.indicator))
                if failure is not None:
                    return failure(request, reply)
            return reply

        super().__init__(snapshot=status(role=role), outer_mutate=mutate)


class WirelessIndicatorTests(unittest.TestCase):
    def connect(self, wire=None, **options):
        wire = wire or IndicatorWire()
        robot = Robot(transport=wire, heartbeat_interval=None, timeout=.02, **options)
        self.addCleanup(robot.close)
        return robot, wire

    def assert_no_send(self, robot, wire, options, error=ValueError):
        before = len(wire.requests)
        with self.assertRaises(error):
            robot.wireless.configure_indicator(**options)
        self.assertEqual(len(wire.requests), before)

    def test_modes_send_only_their_own_fields_once_over_local_usb(self):
        robot, wire = self.connect()
        robot.maintenance.enter()
        for options, expected in (({}, dict(mode="rgb", brightness=8)),
                                  (dict(brightness=1), dict(mode="rgb", brightness=1)),
                                  (dict(mode="rgb", brightness=32), dict(mode="rgb", brightness=32)),
                                  (dict(mode="gpio", pin=12), dict(mode="gpio", pin=12)),
                                  (dict(mode="gpio", pin=0), dict(mode="gpio", pin=0)),
                                  (dict(mode="gpio", pin=48), dict(mode="gpio", pin=48)),
                                  (dict(mode="off"), dict(mode="off"))):
            before = len(wire.requests)
            result = robot.wireless.configure_indicator(**options)
            self.assertEqual(result, dict(saved=True, reboot_required=False,
                                          indicator=wire.indicator))
            self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]],
                             [(OP, expected)])
            self.assertFalse(wire.closed)
            self.assertTrue(wire.maintenance)
        self.assertEqual(wire.remote.requests, [])

    def test_invalid_parameters_and_unrelated_fields_never_send(self):
        robot, wire = self.connect()
        invalid = [dict(mode=value) for value in (None, True, "RGB", "led", "", 1, [])]
        invalid += [dict(brightness=value) for value in (True, False, 0, 33, 8., "8", None)]
        invalid += [dict(mode="gpio", pin=value) for value in (None, True, False, -1, 49, 12., "12")]
        invalid += [dict(mode=mode, pin=12) for mode in ("off", "rgb")]
        invalid += [dict(mode=mode, pin=12 if mode == "gpio" else None, brightness=value)
                    for mode in ("off", "gpio") for value in (0, 16, True, None, 8.)]
        for options in invalid:
            with self.subTest(options=options):
                self.assert_no_send(robot, wire, options)

    def test_reserved_and_owned_gpio_errors_are_left_to_the_core(self):
        for code in ("PIN_RESERVED", "PIN_CONFLICT", "HARDWARE_ERROR", "STORAGE_ERROR"):
            wire = IndicatorWire(failure=lambda request, reply: response(request, code=code))
            robot, _ = self.connect(wire)
            robot.maintenance.enter()
            with self.assertRaises(DeviceError) as raised:
                robot.wireless.configure_indicator("gpio", pin=19)
            self.assertEqual(raised.exception.code, code)
            self.assertEqual(sum(r["op"] == OP for r in wire.requests), 1)

    def test_capability_requires_actual_true_and_explains_both_board_upgrade(self):
        for capability in (_ABSENT, False, None, 1, "true"):
            with self.subTest(capability=capability):
                robot, wire = self.connect(IndicatorWire(capability=capability))
                before = len(wire.requests)
                with self.assertRaisesRegex(UnsupportedCapability, "两板.*升级|升级.*两板"):
                    robot.wireless.configure_indicator()
                self.assertEqual(len(wire.requests), before)

    def test_read_only_closed_and_open_remote_node_are_rejected_before_send(self):
        robot, wire = self.connect(read_only=True)
        self.assert_no_send(robot, wire, {}, UnsupportedCapability)
        robot.close()
        self.assert_no_send(robot, wire, {}, ConnectionLostError)
        robot, wire = self.connect()
        with robot.wireless.node():
            self.assert_no_send(robot, wire, {})

    def test_missing_maintenance_is_visible_without_automatic_enter_start_or_retry(self):
        robot, wire = self.connect()
        before = len(wire.requests)
        with self.assertRaises(DeviceError) as raised:
            robot.wireless.configure_indicator()
        self.assertEqual(raised.exception.code, "MAINTENANCE_REQUIRED")
        self.assertEqual([r["op"] for r in wire.requests[before:]], [OP])
        self.assertFalse(wire.maintenance)

    def test_failures_do_not_replay_or_change_pairing_slots_and_reset_guard(self):
        for failure, expected in (
                (lambda request, reply: None, RequestTimeout),
                (lambda request, reply: response(request, code="STORAGE_ERROR"), DeviceError),
                (lambda request, reply: response(request, dict(saved=False)), ProtocolError),
                (lambda request, reply: (_ for _ in ()).throw(OSError("unplugged")), ConnectionLostError)):
            with self.subTest(expected=expected):
                robot, wire = self.connect(IndicatorWire(failure=failure))
                robot.NOW(MAC, index=3)
                robot.pairing_code(KEY, index=3)
                robot.ip16("192.168.1.60")
                before_slots = copy.deepcopy(robot.wireless._presets)
                robot.wireless._pending_reset = True
                robot.maintenance.enter()
                before = len(wire.requests)
                with self.assertRaises(expected):
                    robot.wireless.configure_indicator()
                self.assertEqual([r["op"] for r in wire.requests[before:]], [OP])
                self.assertEqual(robot.wireless._presets, before_slots)
                self.assertTrue(robot.wireless._pending_reset)
                self.assertTrue(wire.maintenance)

    def test_success_does_not_change_pairing_slots_or_pending_reset_guard(self):
        robot, wire = self.connect()
        robot.NOW(MAC, index=3)
        robot.pairing_code(KEY, index=3)
        robot.pairing_code("f" * 32, index=16)
        before_slots = copy.deepcopy(robot.wireless._presets)
        robot.wireless._pending_reset = True
        robot.maintenance.enter()
        robot.wireless.configure_indicator("gpio", pin=12)
        self.assertEqual(robot.wireless._presets, before_slots)
        self.assertTrue(robot.wireless._pending_reset)
        self.assertNotIn("wireless.configure", [r["op"] for r in wire.requests])

    def test_malformed_success_is_visible_and_never_repeated(self):
        for result in ({}, {"saved": 1, "reboot_required": False},
                       {"saved": True, "reboot_required": True},
                       {"saved": True, "reboot_required": 0}):
            wire = IndicatorWire(failure=lambda request, reply: response(request, result))
            robot, _ = self.connect(wire)
            robot.maintenance.enter()
            with self.assertRaises(ProtocolError): robot.wireless.configure_indicator()
            self.assertEqual(sum(r["op"] == OP for r in wire.requests), 1)

    def test_status_returns_presence_and_indicator_without_claiming_physical_verification(self):
        robot, wire = self.connect(read_only=True)
        result = robot.wireless.status()
        self.assertEqual(result["indicator"], wire.indicator)
        self.assertIs(result["indicator"]["physical_verified"], False)
        self.assertIs(result["peer_connected"], False)
        self.assertEqual([r["op"] for r in wire.requests], ["device.info", "wireless.status"])

    def test_indicator_configuration_is_not_added_to_remote_operation_whitelist(self):
        robot, wire = self.connect()
        before = len(wire.requests)
        with self.assertRaises(UnsupportedCapability):
            _TunnelTransport(robot).write(json.dumps(dict(op=OP, args={"mode": "off"})).encode())
        self.assertEqual(len(wire.requests), before)

    def test_omitted_or_none_colors_keep_the_original_fw5_request(self):
        robot, wire = self.connect(IndicatorWire(colors_capability=_ABSENT))
        robot.maintenance.enter()
        for options in ({}, dict(connected_color=None, traffic_color=None)):
            before = len(wire.requests)
            robot.wireless.configure_indicator(**options)
            self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]],
                             [(OP, dict(mode="rgb", brightness=8))])

    def test_explicit_colors_require_true_colors_capability_without_any_io(self):
        for capability in (_ABSENT, False, None, 1, "true"):
            robot, wire = self.connect(IndicatorWire(colors_capability=capability))
            for options in (dict(connected_color="green"), dict(traffic_color=(0, 0, 8))):
                before = len(wire.requests)
                with self.assertRaisesRegex(UnsupportedCapability, "wireless_indicator_colors"):
                    robot.wireless.configure_indicator(**options)
                self.assertEqual(len(wire.requests), before)

    def test_named_colors_match_ordinary_led_color_and_configuration_never_calls_led_io(self):
        robot, wire = self.connect()
        robot.maintenance.enter()
        for name in ("red", "green", "blue", "yellow", "white", "off"):
            for brightness in (1, 8, 32):
                robot.led.color(name, brightness)
                channels = wire.requests[-1]["args"]
                before = len(wire.requests)
                with patch.object(robot.led, "color", side_effect=AssertionError("must not call LED I/O")), \
                        patch.object(robot.led, "set", side_effect=AssertionError("must not call LED I/O")):
                    robot.wireless.configure_indicator(brightness=brightness,
                        connected_color=name, traffic_color=name)
                self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]],
                    [(OP, dict(mode="rgb", brightness=brightness,
                               connected_color=channels, traffic_color=channels))])

    def test_tuple_colors_are_absolute_led_set_channels_and_only_explicit_fields_are_sent(self):
        robot, wire = self.connect()
        robot.maintenance.enter()
        for field in ("connected_color", "traffic_color"):
            for rgb in ((0, 0, 0), (32, 1, 8), (0, 32, 0)):
                channels = dict(zip(("red", "green", "blue"), rgb))
                robot.led.set(**channels)
                before = len(wire.requests)
                robot.wireless.configure_indicator(brightness=1, **{field: rgb})
                self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]],
                                 [(OP, dict(mode="rgb", brightness=1, **{field: channels}))])

    def test_invalid_colors_and_colors_on_non_rgb_modes_are_rejected_before_send(self):
        robot, wire = self.connect()
        colors = (True, 3, "cyan", "GREEN", "green ", "", [0, 8, 0],
                  {"red": 0, "green": 8, "blue": 0}, (), (0, 8), (0, 8, 0, 0),
                  (True, 0, 0), (0, False, 0), (0, 0, 8.), (0, 0, None), (-1, 0, 0), (0, 33, 0))
        for field in ("connected_color", "traffic_color"):
            for color in colors:
                with self.subTest(field=field, color=color):
                    self.assert_no_send(robot, wire, {field: color})
            for mode in ("off", "gpio"):
                self.assert_no_send(robot, wire,
                    dict(mode=mode, pin=12 if mode == "gpio" else None, **{field: "green"}))

    def test_colored_configuration_failure_keeps_pairing_slots_and_does_not_start_or_retry(self):
        wire = IndicatorWire(failure=lambda request, reply: response(request, code="STORAGE_ERROR"))
        robot, _ = self.connect(wire)
        robot.NOW(MAC, index=3)
        robot.pairing_code(KEY, index=3)
        before_slots = copy.deepcopy(robot.wireless._presets)
        robot.maintenance.enter()
        before = len(wire.requests)
        with self.assertRaises(DeviceError):
            robot.wireless.configure_indicator(connected_color="yellow", traffic_color=(0, 1, 32))
        self.assertEqual([r["op"] for r in wire.requests[before:]], [OP])
        self.assertEqual(robot.wireless._presets, before_slots)
        self.assertFalse(robot.wireless._pending_reset)
        self.assertTrue(wire.maintenance)


class WirelessIndicatorExampleTests(unittest.TestCase):
    @staticmethod
    def example():
        path = Path(__file__).resolve().parents[3] / "examples/portable/41_wireless_indicator.py"
        spec = spec_from_file_location(path.stem, path)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def run_example(self, wires, **options):
        module = self.example()
        remaining = iter(wires)
        output = StringIO()
        def connect(**arguments):
            return Robot(transport=next(remaining), heartbeat_interval=None, timeout=.02, **arguments)
        with patch.object(module, "Robot", side_effect=connect) as factory, redirect_stdout(output):
            result = module.main(**options)
        return result, output.getvalue(), factory

    def test_example_defaults_use_real_local_boards_and_explicit_enter_configure_start(self):
        module = self.example()
        self.assertEqual((module.MASTER_PORT, module.SLAVE_PORT, module.INDICATOR,
                          module.INDICATOR_PIN, module.BRIGHTNESS,
                          module.CONNECTED_COLOR, module.TRAFFIC_COLOR),
                         ("COM5", "COM4", "rgb", 12, 8, "green", "blue"))
        master, slave = IndicatorWire(), IndicatorWire(role="slave")
        result, output, factory = self.run_example([master, slave])
        self.assertEqual(factory.call_args_list[0].kwargs, {"port": "COM5"})
        self.assertEqual(factory.call_args_list[1].kwargs, {"port": "COM4"})
        self.assertEqual(set(result), {"master", "slave"})
        self.assertIn("电脑", output)
        self.assertNotIn(KEY, output)
        for wire in (master, slave):
            ops = [r["op"] for r in wire.requests]
            self.assertLess(ops.index("maintenance.enter"), ops.index(OP))
            self.assertLess(ops.index(OP), ops.index("maintenance.exit"))
            self.assertEqual(sum(op == OP for op in ops), 1)
            self.assertEqual(next(r["args"] for r in wire.requests if r["op"] == OP),
                             dict(mode="rgb", brightness=8,
                                  connected_color=dict(red=0, green=8, blue=0),
                                  traffic_color=dict(red=0, green=0, blue=8)))
            self.assertTrue(wire.closed)
            self.assertFalse(wire.maintenance)
            self.assertEqual(wire.remote.requests, [])
            self.assertFalse(any(op.startswith(("display.", "pages.", "program.", "config.")) for op in ops))

    def test_example_gpio_and_off_omit_irrelevant_arguments(self):
        for mode, expected in (("gpio", dict(mode="gpio", pin=17)), ("off", dict(mode="off"))):
            master, slave = IndicatorWire(), IndicatorWire(role="slave")
            self.run_example([master, slave], indicator=mode, indicator_pin=17)
            for wire in (master, slave):
                self.assertEqual(next(r["args"] for r in wire.requests if r["op"] == OP), expected)

    def test_partial_configuration_closes_both_but_preserves_maintenance_and_never_starts(self):
        for fail_first in (False, True):
            failed = IndicatorWire(failure=lambda request, reply: response(request, code="STORAGE_ERROR"))
            master = failed if fail_first else IndicatorWire()
            slave = IndicatorWire(role="slave") if fail_first else failed
            slave.snapshot["role"] = "slave"
            module, output = self.example(), StringIO()
            wires = iter((master, slave))
            with patch.object(module, "Robot", side_effect=lambda **kw: Robot(
                    transport=next(wires), heartbeat_interval=None, timeout=.02, **kw)), redirect_stdout(output):
                with self.assertRaises(DeviceError): module.main()
            self.assertIn("可能只有一板保存", output.getvalue())
            self.assertIn("维护", output.getvalue())
            for wire in (master, slave):
                self.assertTrue(wire.closed and wire.maintenance)
                self.assertNotIn("maintenance.exit", [r["op"] for r in wire.requests])
            self.assertEqual(sum(r["op"] == OP for r in master.requests), 1)
            self.assertEqual(sum(r["op"] == OP for r in slave.requests), 0 if fail_first else 1)

    def test_example_rejects_bad_roles_and_old_peer_before_saving(self):
        for master, slave in ((IndicatorWire(role="slave"), IndicatorWire(role="master")),
                              (IndicatorWire(), IndicatorWire(role="slave", capability=False))):
            with self.assertRaises((RuntimeError, UnsupportedCapability)):
                self.run_example([master, slave])
            for wire in (master, slave):
                self.assertTrue(wire.closed)
                self.assertFalse(any(r["op"] in (OP, "maintenance.exit") for r in wire.requests))

    def test_example_rejects_same_or_auto_ports_before_opening_usb(self):
        module = self.example()
        for master_port, slave_port in (("COM5", "com5"), ("AUTO", "COM4"), ("COM5", ""), (None, "COM4")):
            with patch.object(module, "Robot") as factory:
                with self.assertRaises(ValueError):
                    module.main(master_port=master_port, slave_port=slave_port)
                factory.assert_not_called()

    def test_example_checks_both_boards_colors_capability_before_maintenance(self):
        for old_role in ("master", "slave"):
            master = IndicatorWire(colors_capability=_ABSENT if old_role == "master" else True)
            slave = IndicatorWire(role="slave", colors_capability=_ABSENT if old_role == "slave" else True)
            with self.assertRaisesRegex(UnsupportedCapability, "wireless_indicator_colors"):
                self.run_example([master, slave])
            for wire in (master, slave):
                self.assertTrue(wire.closed)
                self.assertFalse(any(r["op"] in ("maintenance.enter", OP, "maintenance.exit")
                                     for r in wire.requests))

    def test_example_passes_custom_named_and_absolute_tuple_colors_to_both_boards(self):
        master, slave = IndicatorWire(), IndicatorWire(role="slave")
        self.run_example([master, slave], connected_color="yellow", traffic_color=(32, 0, 5), brightness=3)
        for wire in (master, slave):
            self.assertEqual(next(r["args"] for r in wire.requests if r["op"] == OP),
                             dict(mode="rgb", brightness=3,
                                  connected_color=dict(red=3, green=3, blue=0),
                                  traffic_color=dict(red=32, green=0, blue=5)))

    def test_example_can_explicitly_omit_new_colors_for_fw5(self):
        master = IndicatorWire(colors_capability=_ABSENT)
        slave = IndicatorWire(role="slave", colors_capability=_ABSENT)
        self.run_example([master, slave], connected_color=None, traffic_color=None)
        for wire in (master, slave):
            self.assertEqual(next(r["args"] for r in wire.requests if r["op"] == OP),
                             dict(mode="rgb", brightness=8))


if __name__ == "__main__":
    unittest.main()
