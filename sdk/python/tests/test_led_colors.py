"""Preserve ordinary RGB API requests and errors while sharing color parsing."""

import unittest

from ai_robot import Robot
from test_sdk import ScriptTransport


class LedColorCompatibilityTests(unittest.TestCase):
    def connect(self):
        wire = ScriptTransport()
        robot = Robot(transport=wire, heartbeat_interval=None, timeout=.02)
        self.addCleanup(robot.close)
        return robot, wire

    def test_named_colors_keep_defaults_aliases_zero_and_exact_rgb_payload(self):
        robot, wire = self.connect()
        names = {"red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1),
                 "yellow": (1, 1, 0), "white": (1, 1, 1), "off": (0, 0, 0)}
        for operation in (robot.led.color, robot.led.set_color):
            for name, multipliers in names.items():
                for brightness in (None, 0, 1, 32):
                    before = len(wire.requests)
                    if brightness is None: operation(name)
                    else: operation(name, brightness)
                    level = 16 if brightness is None else brightness
                    self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]],
                        [("led.set", dict(zip(("red", "green", "blue"),
                                               (channel * level for channel in multipliers))))])

    def test_set_and_alias_keep_absolute_channels_defaults_and_off_request(self):
        robot, wire = self.connect()
        for operation in (robot.led.set, robot.led.set_rgb):
            for options in ({}, dict(red=32, green=1, blue=8), dict(green=0)):
                before = len(wire.requests)
                operation(**options)
                self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]],
                                 [("led.set", {**dict(red=0, green=0, blue=0), **options})])
        before = len(wire.requests)
        robot.led.off()
        self.assertEqual([(r["op"], r["args"]) for r in wire.requests[before:]], [("led.off", {})])

    def test_color_keeps_named_only_contract_and_original_error_priority(self):
        robot, wire = self.connect()
        before = len(wire.requests)
        for name in ((1, 0, 0), [1, 0, 0], {}, None, 1, "cyan", "RED", " red"):
            with self.assertRaises(ValueError) as raised:
                robot.led.color(name, brightness=True)
            self.assertEqual(str(raised.exception), "颜色须为 red/green/blue/yellow/white/off")
        for value in (True, False, -1, 33, 1., "1", None):
            with self.assertRaises(ValueError) as raised: robot.led.color("red", value)
            self.assertEqual(str(raised.exception), "brightness 必须为 0～32 的整数")
        self.assertEqual(len(wire.requests), before)

    def test_set_keeps_channel_errors_order_and_boolean_rejection_without_io(self):
        robot, wire = self.connect()
        before = len(wire.requests)
        for channel in ("red", "green", "blue"):
            for value in (True, False, -1, 33, 1., "1", None):
                with self.assertRaises(ValueError) as raised: robot.led.set(**{channel: value})
                self.assertEqual(str(raised.exception), f"{channel} 必须为 0～32 的整数")
        with self.assertRaisesRegex(ValueError, "^red "):
            robot.led.set(red=True, green=True, blue=True)
        self.assertEqual(len(wire.requests), before)


if __name__ == "__main__":
    unittest.main()
