"""Interactive saved pages share one USB owner; these tests open no port."""
import copy
import unittest

from ai_robot import Program, Robot, UnsupportedCapability
from test_sdk import ScriptTransport


class InteractiveProgramTests(unittest.TestCase):
    def setUp(self):
        def mutate(request, result):
            if request['op'] == 'device.info':
                result['data']['capabilities'].update(standalone_program=True,
                    standalone_page_program=True, standalone_interactive_program=True)
            return result
        self.wire = ScriptTransport(mutate=mutate)
        self.robot = Robot(transport=self.wire, heartbeat_interval=None)
        self.addCleanup(self.robot.close)

    def test_start_is_explicit_and_default_wire_contract_stays_unchanged(self):
        self.robot.program.start()
        self.assertEqual(self.wire.requests[-1]['args'], {})
        self.robot.program.start(interactive=True)
        self.assertEqual(self.wire.requests[-1]['args'], {'interactive': True})
        self.robot.program.start(interactive=False)
        self.assertEqual(self.wire.requests[-1]['args'], {})
        count = len(self.wire.requests)
        for value in (1, None, 'true'):
            with self.assertRaises(ValueError): self.robot.program.start(interactive=value)
        self.assertEqual(len(self.wire.requests), count)

    def test_runtime_page_calls_use_program_rpc_without_saving_or_starting(self):
        before = len(self.wire.requests)
        self.robot.program.show_page(2)
        self.robot.program.set_page_text('page2', 1, '正在识别\n请稍候')
        self.assertEqual([item['op'] for item in self.wire.requests[before:]],
                         ['program.page.show', 'program.page.text'])
        self.assertEqual(self.wire.requests[-2]['args'], {'id': 'page2'})
        self.assertEqual(self.wire.requests[-1]['args'],
                         {'page_id': 'page2', 'index': 1, 'text': '正在识别\n请稍候'})

    def test_capability_guard_and_arguments_reject_before_io(self):
        count = len(self.wire.requests)
        for id in (True, 0, 9, '', 'bad name'):
            with self.assertRaises(ValueError): self.robot.program.show_page(id)
        for index in (-1, 64, True, 1.0):
            with self.assertRaises(ValueError): self.robot.program.set_page_text(1, index, 'ok')
        for text in ('', 'x' * 193, 'a\0b', '\r', '\ud800'):
            with self.assertRaises(ValueError): self.robot.program.set_page_text(1, 0, text)
        self.assertEqual(len(self.wire.requests), count)
        self.robot._info['capabilities']['standalone_interactive_program'] = False
        for call in (lambda: self.robot.program.start(interactive=True),
                     lambda: self.robot.program.show_page(1),
                     lambda: self.robot.program.set_page_text(1, 0, 'ok')):
            with self.assertRaises(UnsupportedCapability): call()
        self.assertEqual(len(self.wire.requests), count)
        self.robot.program.start()

    def test_page_clock_builds_only_bounded_drawing_and_shares_region_budget(self):
        flow = Program()
        flow.display.set(panel='st7735s_128x160', rotation=1, backlight=16)
        flow.variables.integer('elapsed', step=1, interval=1)
        def page(p):
            p.display.clock(x=0, y=0, width=70, height=32, format='datetime')
            p.display.value('elapsed', x=0, y=32, width=70, height=16)
        flow.pages.define(1, page)
        flow.pages.show(1)
        model = flow.to_dict()
        self.assertEqual(model['pages'][0]['steps'][0], {'op': 'display.clock', 'args':
            dict(x=0, y=0, width=70, height=32, format='datetime', color=65535, background=0)})
        self.assertEqual(Program.from_dict(model).to_dict(), model)
        invalid = copy.deepcopy(model)
        invalid['pages'][0]['steps'][1]['args']['y'] = 31
        with self.assertRaises(ValueError): Program.from_dict(invalid)
        invalid = copy.deepcopy(model)
        invalid['steps'].append(invalid['pages'][0]['steps'][0])
        with self.assertRaises(ValueError): Program.from_dict(invalid)
        for fmt, width, height in (('time', 55, 16), ('date', 69, 16), ('datetime', 70, 31), ('unknown', 70, 32)):
            with self.assertRaises(ValueError):
                flow.pages.define(2, lambda p: p.display.clock(format=fmt, x=0, y=0, width=width, height=height))


if __name__ == '__main__': unittest.main()
