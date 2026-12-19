"""Autonomous hardware test models and capability checks before USB mutation."""

import unittest

from ai_robot import Program, Robot, UnsupportedCapability
from test_sdk import ScriptTransport


class HardwareTestModelTests(unittest.TestCase):
    def test_default_builders_round_trip_the_model(self):
        actions = (
            lambda p: p.test.audio(),
            lambda p: p.test.audio('record', mic_channel='right', min_peak=200),
            lambda p: p.test.audio('echo', seconds=1.25),
            lambda p: p.test.sd('probe', cd=-1),
            lambda p: p.test.sd('onboard'),
            lambda p: p.test.sd('files', text='板端读写\n'),
            lambda p: p.test.camera(format='jpeg', sensor_pid=0x3660),
            lambda p: p.test.network('clock', timeout=30),
        )
        for make in actions:
            with self.subTest(make=make):
                flow = Program()
                self.assertIs(make(flow), flow)
                flow.wait(5)
                model = flow.to_dict()
                self.assertEqual(Program.from_dict(model).to_dict(), model)
        tone = Program().test.audio().to_dict()['steps'][0]['args']
        self.assertEqual((tone['din'], tone['dout'], tone['sd']), (-1, 40, 39))
        self.assertEqual(Program().test.sd('onboard').to_dict()['steps'][0]['args'], {'mode': 'onboard'})

    def test_invalid_parameters_and_resources_are_rejected(self):
        invalid = (
            lambda p: p.test.audio(seconds=True),
            lambda p: p.test.audio('record', dout=40),
            lambda p: p.test.audio('echo', din=42),
            lambda p: p.test.sd('files', text='中' * 43),
            lambda p: p.test.sd('probe', clk=8),
            lambda p: p.test.camera(format='jpeg', min_luma=10),
            lambda p: p.test.camera(format='auto', show=True),
            lambda p: p.test.camera(show=True).to_dict(),
            lambda p: p.test.network('wifi', timeout=float('nan')),
        )
        for make in invalid:
            with self.subTest(make=make), self.assertRaises(ValueError):
                make(Program())
        flow = Program()
        flow.servo.set(42)
        flow.test.audio()
        with self.assertRaises(ValueError):
            flow.to_dict()

    def test_diagnostics_are_single_and_top_level(self):
        flow = Program()
        flow.test.sd('onboard')
        flow.test.camera()
        with self.assertRaises(ValueError):
            flow.to_dict()
        root = Program()
        root.digital.set(2, 'input_pullup')
        root.when_digital(2, 0, then=Program().test.network())
        with self.assertRaises(ValueError):
            root.to_dict()


class HardwareTestUploadTests(unittest.TestCase):
    def connect(self, supported):
        def capabilities(request, reply):
            if request['op'] == 'device.info':
                reply['data']['capabilities'].update(standalone_program=True,
                                                      standalone_hardware_tests=supported)
            return reply

        wire = ScriptTransport(mutate=capabilities)
        robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(robot.close)
        return robot.program, wire

    def test_old_firmware_and_loop_exit_without_entering_maintenance(self):
        flow = Program().test.sd('onboard')
        for supported, loop, error in ((False, False, UnsupportedCapability), (True, True, ValueError)):
            program, wire = self.connect(supported)
            before = len(wire.requests)
            with self.assertRaises(error):
                program.save(flow, loop=loop, autostart=True)
            self.assertEqual(len(wire.requests), before)

    def test_valid_program_is_saved_via_the_existing_slot(self):
        program, wire = self.connect(True)
        flow = Program().test.camera()
        program.save(flow, autostart=True)
        requests = wire.requests[-3:]
        self.assertEqual([req['op'] for req in requests], ['maintenance.enter', 'program.save', 'maintenance.exit'])
        self.assertEqual(requests[1]['args'], {'program': flow.to_dict(), 'loop': False, 'autostart': True})
