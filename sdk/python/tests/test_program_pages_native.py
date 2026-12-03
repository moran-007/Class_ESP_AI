"""SDK and production C++ page programs, using simulated hardware only."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from ai_robot import DeviceError, Program, Robot
from test_native_integration import ProcessTransport


def page_flow():
    flow = Program()
    flow.display.set(panel='st7735s_128x160', rotation=1, backlight=16)
    flow.variables.integer('count', start=-2, step=1, interval=.05)
    flow.pages.defaults(variable='count')
    return flow


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE'), 'native core not configured')
class PageProgramNativeTests(unittest.TestCase):
    def transport(self, path):
        wire = ProcessTransport(os.environ['AI_MAKER_NATIVE'], path)
        self.addCleanup(wire.close)
        return wire

    def status(self, wire):
        wire.write(json.dumps(dict(kind='request', protocol_version=1,
            request_id='page-boot', op='device.status', args={})).encode() + b'\n')
        data = bytearray()
        while b'\n' not in data:
            chunk = wire.read(4096, 2)
            self.assertTrue(chunk, 'native response must arrive')
            data.extend(chunk)
            self.assertLessEqual(len(data), 4096)
        response = json.loads(data)
        self.assertTrue(response['ok'])
        return response['data']

    def test_restart_hidden_variable_latest_page_no_runtime_rewrites_and_takeover(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'state.json'
            flow = page_flow()
            flow.pages.show(1)
            flow.wait(.25)
            flow.pages.show(3)
            with Robot(transport=self.transport(path), heartbeat_interval=.2) as robot:
                self.assertTrue(robot.get_info()['capabilities']['standalone_page_program'])
                robot.program.save(flow, autostart=True)
                self.assertEqual(robot.program.download()['program'], flow.to_dict())
                self.assertFalse(robot.program.info()['running'])
            stored = Path(str(path) + '.program')
            digest = hashlib.sha256(stored.read_bytes()).digest()
            boot = self.transport(path)
            initial = self.status(boot)
            self.assertFalse(initial['session_active'])
            self.assertEqual(initial['program']['page'], 'page1')
            self.assertEqual(initial['program']['variables']['count'], -2)
            time.sleep(.12)
            hidden = self.status(boot)
            self.assertEqual(hidden['program']['page'], 'page1')
            self.assertGreaterEqual(hidden['program']['variables']['count'], 0)
            time.sleep(.17)
            shown = self.status(boot)
            self.assertEqual(shown['program']['page'], 'page3')
            self.assertGreaterEqual(shown['program']['variables']['count'], 3)
            self.assertTrue(shown['program']['running'])
            self.assertTrue(shown['display']['active'])
            self.assertEqual(hashlib.sha256(stored.read_bytes()).digest(), digest)
            with Robot(transport=boot, heartbeat_interval=.2) as robot:
                self.assertFalse(robot.program.info()['running'])
                reset = robot.program.start()
                self.assertEqual(reset['variables']['count'], -2)
                started = robot.program.info()
                self.assertEqual(started['page'], 'page1')
                robot.program.stop()
                self.assertFalse(robot.program.info()['running'])

    def test_manual_signed_variables_conditional_page_and_main_loop_preserve_values(self):
        with tempfile.TemporaryDirectory() as folder:
            flow = Program()
            flow.display.set(panel='st7735s_128x160', backlight=16)
            flow.variables.integer('manual', start=-10)
            flow.pages.defaults(variable='manual')
            flow.variables.set('manual', -7)
            flow.variables.add('manual', 9)
            yes, no = Program(), Program()
            yes.pages.show(3)
            no.pages.show(2)
            flow.when_variable('manual', '==', 2, then=yes, otherwise=no)
            with Robot(transport=self.transport(Path(folder)/'manual.json'), heartbeat_interval=.2) as robot:
                robot.program.save(flow)
                robot.program.start()
                info = robot.program.info()
                self.assertTrue(info['running'])
                self.assertEqual(info['variables']['manual'], 2)
                self.assertEqual(info['page'], 'page3')
                with self.assertRaises(DeviceError) as conflict: robot.led.off()
                self.assertEqual(conflict.exception.code, 'RESOURCE_CONFLICT')
                robot.program.stop()
                looping = Program()
                looping.display.set(panel='st7735s_128x160', backlight=16)
                looping.variables.integer('manual', start=0)
                looping.pages.defaults(variable='manual')
                looping.pages.show(3)
                looping.variables.add('manual', 1)
                looping.wait(.05)
                robot.program.save(looping, loop=True)
                robot.program.start()
                first = robot.program.info()['variables']['manual']
                for _ in range(3):
                    time.sleep(.06)
                    robot.program.info()
                    robot.program.info()
                later = robot.program.info()
                self.assertGreater(later['variables']['manual'], first)
                self.assertEqual(later['page'], 'page3')

    def test_replaced_default_page_and_direct_drawing_leave_page_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            flow = page_flow()
            def custom(page):
                page.display.fill('blue')
                page.display.text('custom')
                page.display.value('count', width=7, height=16, x=0, y=40)
            flow.pages.define(1, custom, replace=True)
            flow.pages.show(1)
            flow.wait(.1)
            flow.display.fill('red')
            with Robot(transport=self.transport(Path(folder)/'custom.json'), heartbeat_interval=.2) as robot:
                robot.program.save(flow)
                self.assertEqual(robot.program.download()['program'], flow.to_dict())
                robot.program.start()
                self.assertEqual(robot.program.info()['page'], 'page1')
                time.sleep(.12)
                later = robot.program.info()
                self.assertEqual(later['page'], '')
                self.assertTrue(later['running'])
                self.assertGreaterEqual(later['variables']['count'], 0)
                robot.program.clear()
                self.assertFalse(robot.program.info()['saved'])

    def test_signed_add_and_timer_overflow_stop_with_explicit_error(self):
        with tempfile.TemporaryDirectory() as folder:
            for index, (start, step, interval, delta) in enumerate((
                    (2**63-1, 1, .05, None), (-(2**63), -1, .05, None),
                    (2**63-1, 0, None, 1), (-(2**63), 0, None, -1))):
                with self.subTest(start=start, step=step, delta=delta):
                    flow = Program()
                    flow.variables.integer('edge', start=start, step=step, interval=interval)
                    if delta is not None: flow.variables.add('edge', delta)
                    else: flow.wait(.1)
                    with Robot(transport=self.transport(Path(folder)/f'edge{index}.json'), heartbeat_interval=.2) as robot:
                        robot.program.save(flow)
                        robot.program.start()
                        if interval: time.sleep(.07)
                        info = robot.program.info()
                        self.assertFalse(info['running'])
                        self.assertIn('signed64', info['error'])

    def test_near_limit_unicode_model_saves_and_downloads_within_jsonl(self):
        flow = page_flow()
        flow.pages.show(3)
        model = flow.to_dict()
        page_steps = model['pages'][0]['steps']
        for _ in range(16):
            page_steps.append(dict(op='display.text', args=dict(
                text='数' * 64, x=0, y=80, color=65535)))
            try:
                Program.from_dict(model)
            except ValueError:
                page_steps.pop()
                break
        base = json.loads(json.dumps(model))
        for length in range(192, 0, -1):
            candidate = json.loads(json.dumps(base))
            candidate['pages'][0]['steps'].append(dict(op='display.text',
                args=dict(text='x' * length, x=0, y=100, color=65535)))
            try:
                flow = Program.from_dict(candidate)
            except ValueError:
                continue
            break
        size = len(json.dumps(flow.to_dict(), ensure_ascii=False,
                              separators=(',', ':')).encode('utf-8'))
        self.assertGreaterEqual(size, 3000)
        self.assertLessEqual(size, 3072)
        with tempfile.TemporaryDirectory() as folder:
            with Robot(transport=self.transport(Path(folder)/'large.json'),
                       heartbeat_interval=.2) as robot:
                robot.program.save(flow)
                self.assertEqual(robot.program.download()['program'], flow.to_dict())
                robot.program.start()
                self.assertEqual(robot.program.info()['page'], 'page3')


if __name__ == '__main__':
    unittest.main()
