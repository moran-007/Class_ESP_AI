"""Independent Python programs claim only the peripherals they explicitly use.

These tests use the production C++ core with simulated hardware, never serial IO.
"""
import copy
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import ai_robot
from ai_robot import DeviceError, Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE'), 'needs production core')
class SessionPinsNativeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / 'state.json'

    def connect(self):
        wire = ProcessTransport(os.environ['AI_MAKER_NATIVE'], self.state)
        self.addCleanup(wire.close)
        robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(robot.close)
        return robot

    def conflict(self, action):
        with self.assertRaises(DeviceError) as raised:
            action()
        self.assertEqual(raised.exception.code, 'RESOURCE_CONFLICT')

    def test_saved_screen_and_servo_do_not_reserve_a_new_program(self):
        with self.connect() as first:
            first.servo.configure('saved_arm', 14)
            first.display.configure('st7735s_128x160', backlight=16)
            first.start()
            saved = copy.deepcopy(first.config.get()['config'])
        with self.connect() as independent:
            independent.start()
            for pin in (4, 5, 6, 7, 15, 16, 14):
                independent.digital.set(pin, 'output')
                independent.digital.write(pin, 1)
                self.assertEqual(independent.digital.read(pin), 1)
            self.assertEqual(independent.config.get()['config'], saved)
            self.assertEqual(independent.get_info()['limits']['pwm_channels'], 4)
            self.conflict(independent.display.begin)
            self.conflict(lambda: independent.servo.move('saved_arm', 90))
            independent.servo.release('saved_arm')
            self.assertEqual(independent.digital.read(14), 1)

    def test_gpio_first_conflicts_do_not_stop_or_reconfigure_anything(self):
        with self.connect() as robot:
            robot.start()
            robot.digital.set(4, 'output')
            robot.digital.write(4, 1)
            before = copy.deepcopy(robot.config.get())
            for configure in (
                lambda: robot.display.set(panel='st7735s_128x160', backlight=16),
                lambda: robot.servo.set(4),
                lambda: robot.audio.set(bclk=4, ws=41, din=21, dout=40, sd=39),
                lambda: robot.display.configure('st7735s_128x160', backlight=16),
                lambda: robot.servo.configure('saved_arm', 4),
            ):
                with self.subTest(configure=configure):
                    self.conflict(configure)
                    self.assertEqual(robot.config.get(), before)
                    self.assertFalse(robot.get_status()['maintenance'])
                    self.assertEqual(robot.digital.read(4), 1)

    def test_independent_devices_keep_outputs_and_reserve_only_their_pins(self):
        with self.connect() as robot:
            robot.start()
            robot.digital.set(8, 'output')
            robot.digital.write(8, 1)
            robot.servo.set(14, name='arm')
            robot.servo.move('arm', 90)
            robot.display.set(panel='st7735s_128x160', backlight=16)
            robot.audio.set()
            robot.start()
            self.assertEqual(robot.digital.read(8), 1)
            self.assertTrue(robot.get_status()['servos'][0]['active'])
            for pin in (4, 5, 6, 7, 15, 16, 14, 42, 41, 21, 40, 39):
                self.conflict(lambda pin=pin: robot.digital.set(pin, 'output'))
            robot.display.unconfigure()
            robot.digital.set(4, 'output')
            self.assertEqual(robot.digital.read(8), 1)
            self.assertTrue(robot.get_status()['servos'][0]['active'])
            self.assertTrue(robot.audio.info()['active'])
            robot.audio.unconfigure()
            robot.digital.set(42, 'output')
            self.assertEqual(robot.digital.read(8), 1)

    def test_temporary_set_and_recording_use_session_wiring_without_saving_it(self):
        with self.connect() as first:
            first.servo.configure('saved_arm', 12)
            first.start()
            saved = copy.deepcopy(first.config.get()['config'])
        with self.connect() as robot:
            robot.servo.set(14, name='temporary_arm')
            robot.display.set(panel='st7735s_128x160', backlight=16)
            robot.start()
            self.assertEqual(robot.config.get()['config'], saved)
            current = robot.config.get()['session_config']
            self.assertEqual(current['servos'][0]['pin'], 14)
            robot.program.begin()
            robot.servo.move('temporary_arm', 90)
            robot.display.text('session wiring')
            flow = robot.program.end().to_dict()
            self.assertEqual(flow['config'], current)
            robot.program.save(loop=False, autostart=False)
            robot.program.start()
            robot.program.stop()
            self.assertEqual(robot.config.get()['config'], saved)
        with self.connect() as last:
            self.assertEqual(last.config.get()['config'], saved)
            self.assertFalse(last.config.get()['session_config']['servos'])
            self.assertNotIn('display', last.config.get()['session_config'])
            last.start()
            last.digital.set(14, 'output')

    def test_portable_example_runs_against_the_production_core(self):
        robot = self.connect()
        example = Path(__file__).resolve().parents[3] / 'examples/portable/48_session_pins.py'
        with patch.object(ai_robot, 'Robot', return_value=robot), \
             patch.object(Robot, 'wait', return_value=None), \
             patch('sys.argv', [str(example), '--run', '--pin', '4']):
            runpy.run_path(str(example), run_name='__main__')
        self.assertTrue(robot._closed)
        self.assertIsNotNone(robot._transport.process.returncode)


if __name__ == '__main__':
    unittest.main()
