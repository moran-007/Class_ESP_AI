"""Generic peripheral APIs against the production protocol and a host adapter."""

import os
from pathlib import Path
import unittest

from ai_robot import DeviceError, Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get("AI_MAKER_NATIVE"), "Host C++ core unavailable")
class PeripheralsTests(unittest.TestCase):
    def setUp(self):
        wire = ProcessTransport(Path(os.environ["AI_MAKER_NATIVE"]))
        self.addCleanup(wire.close)
        self.robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(self.robot.close)

    def test_ownership_and_transfers(self):
        robot = self.robot
        robot.i2c.set(4, 5)
        with self.assertRaises(DeviceError) as conflict:
            robot.spi.set(4, 6, 7, 8)
        self.assertEqual(conflict.exception.code, "RESOURCE_CONFLICT")
        with self.assertRaises(DeviceError) as conflict:
            robot.digital.set(5, "output")
        self.assertEqual(conflict.exception.code, "RESOURCE_CONFLICT")
        self.assertEqual(robot.i2c.transfer(0x40, write=b"\x01", read=2), b"\x40\x40")
        robot.i2c.release()
        robot.spi.set(4, 6, 7, 8)
        self.assertEqual(robot.spi.transfer(b"\x01\xff"), b"\x01\xff")
        robot.uart.set(11, 12)
        self.assertEqual(robot.uart.write(b"abc"), 3)
        self.assertEqual(robot.uart.read(16), b"abc")
        self.assertEqual(robot.uart.read(16), b"")
        robot.stop()
        owners = {item["pin"]: item["owner"] for item in robot.list_pins()}
        self.assertTrue(all(not owners[pin] for pin in (4, 6, 7, 8, 11, 12)))

    def test_encoder_and_servo_can_coexist(self):
        robot = self.robot
        robot.encoder.set(4, 5)
        self.assertEqual(robot.encoder.read(), 0)
        robot.servo.set(12, name="arm")
        self.assertFalse(robot.servo.move("arm", 60)["position_verified"])
        robot.encoder.clear()
        robot.encoder.release()
        robot.digital.set(4, pull="up")
