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

    def test_output_guard_is_exposed_and_explicit_setup_rearms(self):
        robot = self.robot
        status = robot.digital.set(4, "output", initial=1, timeout_ms=1000, safe_level=0)
        self.assertEqual((status["timeout_ms"], status["safe_level"]), (1000, 0))
        robot.pwm.set(5, frequency=25000, timeout_ms=1000, safe_level=1)
        robot.pwm.write(5, 30.5)
        robot.stop()
        self.assertEqual(robot.digital.read(4), 0)
        with self.assertRaises(DeviceError) as latched:
            robot.pwm.write(5, 50)
        self.assertEqual(latched.exception.code, "OUTPUT_GUARD_LATCHED")
        robot.digital.set(4, "output", timeout_ms=1000)
        robot.digital.write(4, 1)
        self.assertEqual(robot.digital.read(4), 1)

    def test_analog_sampling_input_and_optical_peripherals(self):
        robot = self.robot
        robot.analog.set(4)
        self.assertEqual(robot.analog.read(4), 1234)
        self.assertEqual(robot.analog.read(4, samples=16, filter="median"), 1234)
        self.assertEqual(robot.analog.read_mv(4, samples=4, attenuation_db=2.5), 900)
        robot.digital.set(4, pull="up", debounce_ms=20, edge="both")
        self.assertEqual(robot.digital.edges(4)["events"], [])
        self.assertEqual(robot.digital.pulse_in(4, level=0), 580)
        self.assertIsNone(robot.digital.pulse_in(4, timeout_us=100))
        robot.ir.set(5)
        self.assertIsNone(robot.ir.read())
        robot.ws2812.set(6, 2)
        self.assertEqual(robot.ws2812.write(bytes((255, 0, 0, 0, 0, 255)))["written"], 2)
        self.assertFalse(robot.ws2812.off()["physical_verified"])
        robot.ws2812.release()
        robot.ir.release()
        robot.digital.set(5)
        robot.digital.set(6)

    def test_motion_sdk_dispatch_and_group_release(self):
        robot = self.robot
        robot.motor.set("left", pwm_pin=4, dir_pin=5, enable_pin=6)
        self.assertEqual(robot.motor.write("left", 18)["speed"], 18)
        self.assertEqual(robot.motor.stop("left")["state"], "idle")
        robot.stepper.set(7, 8, 9, max_speed=300, acceleration=500)
        move = robot.stepper.move(-100)
        self.assertEqual((move["state"], move["requested_steps"]), ("moving", -100))
        self.assertFalse(move["physical_verified"])
        self.assertEqual(robot.stepper.stop()["state"], "stopped")
        robot.esc.set(11, idle_us=1100, max_us=1940, arm_ms=5000)
        with self.assertRaises(DeviceError) as latched:
            robot.esc.write(5)
        self.assertEqual(latched.exception.code, "OUTPUT_GUARD_LATCHED")
        self.assertEqual(robot.esc.arm()["state"], "arming")
        self.assertEqual(robot.esc.disarm()["pulse_us"], 1100)
        robot.stop()
        owners = {item["pin"]: item["owner"] for item in robot.list_pins()}
        self.assertTrue(all(not owners[pin] for pin in (4, 5, 6, 7, 8, 9, 11)))
