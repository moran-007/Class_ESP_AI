"""Bounded page-function compilation, variables and old-firmware boundaries."""
import copy
import unittest

from ai_robot import Program, Robot, ProtocolError, UnsupportedCapability
from test_sdk import ScriptTransport


def screen_flow():
    flow = Program()
    flow.display.set(panel='st7735s_128x160', rotation=1, backlight=16)
    return flow


def dynamic_flow():
    flow = screen_flow()
    flow.variables.integer('count', start=-3, step=1, interval=.05)
    def home(page):
        page.display.fill('black')
        page.display.text('计数', x=8, y=8)
        page.display.value('count', x=8, y=40, width=140, height=20)
    flow.pages.define(1, home)
    flow.pages.show(1)
    return flow


class PageProgramModelTests(unittest.TestCase):
    def test_old_program_stays_schema1_and_new_program_roundtrips(self):
        old = Program()
        old.led.off()
        self.assertEqual(old.to_dict(), {'schema_version': 1,
            'config': {'schema_version': 1, 'servos': []},
            'steps': [{'op': 'led.off', 'args': {}}]})
        flow = dynamic_flow()
        model = flow.to_dict()
        self.assertEqual(set(model), {'schema_version', 'config', 'variables', 'pages', 'steps'})
        self.assertEqual(model['schema_version'], 2)
        self.assertEqual(model['pages'][0]['id'], 'page1')
        self.assertEqual(model['variables'], [dict(name='count', start=-3, step=1, interval_ms=50)])
        self.assertEqual(Program.from_dict(model).to_dict(), model)
        model['pages'][0]['steps'].clear()
        self.assertEqual(len(flow.to_dict()['pages'][0]['steps']), 3)

    def test_callback_runs_once_and_snapshots_do_not_retain_python(self):
        calls, captured = [], []
        def draw(page):
            calls.append(page)
            captured.append(page)
            page.display.fill('red')
        flow = screen_flow()
        flow.pages.define('home', draw)
        snapshot = flow.to_dict()
        flow.to_dict()
        Program.from_dict(snapshot).to_dict()
        self.assertEqual(len(calls), 1)
        captured[0].display.text('later')
        self.assertEqual(flow.to_dict(), snapshot)
        self.assertNotIn('callback', repr(snapshot))

    def test_failed_callback_invalid_geometry_and_replace_are_atomic(self):
        flow = dynamic_flow()
        original = flow.to_dict()
        def failed(page):
            page.display.fill('red')
            raise RuntimeError('construction failed')
        with self.assertRaises(RuntimeError): flow.pages.define(2, failed)
        with self.assertRaises(ValueError):
            flow.pages.define(2, lambda page: page.display.rect(159, 0, 2, 1))
        with self.assertRaises(ValueError): flow.pages.define(1, lambda page: page.display.fill('blue'))
        self.assertEqual(flow.to_dict(), original)
        flow.pages.define(1, lambda page: page.display.fill('blue'), replace=True)
        self.assertEqual(len(flow.to_dict()['pages']), 1)
        self.assertEqual(flow.to_dict()['pages'][0]['steps'][0]['args']['color'], 31)
        flow.pages.define(2, lambda page: page.display.fill('red'), replace=True)
        self.assertEqual(len(flow.to_dict()['pages']), 2)

    def test_page_collector_rejects_hardware_wait_reconfiguration_and_empty_pages(self):
        for callback in (lambda page: page.wait(1), lambda page: page.digital.set(2),
                         lambda page: page.display.set(), lambda page: page.display.counter(),
                         lambda page: page.display.release()):
            flow = screen_flow()
            before = flow.to_dict()
            with self.assertRaises(AttributeError): flow.pages.define(1, callback)
            self.assertEqual(flow.to_dict(), before)
        with self.assertRaises(ValueError): screen_flow().pages.define(1, lambda page: None)
        with self.assertRaises(AttributeError): screen_flow().display.value('count')

    def test_variable_set_add_and_conditions_allow_root_references_in_branches(self):
        flow = dynamic_flow()
        flow.variables.integer('manual', start=-(2**63))
        yes, no = Program(), Program()
        yes.variables.add('manual', -(2**31))
        yes.pages.show(1)
        no.variables.set('manual', 2**63 - 1)
        flow.when_variable('count', '>=', -2, then=yes, otherwise=no)
        model = flow.to_dict()
        condition = model['steps'][-1]
        self.assertEqual(condition['op'], 'if.variable')
        self.assertEqual(condition['then'][0], {'op': 'variable.add', 'args': {'name': 'manual', 'delta': -(2**31)}})
        self.assertEqual(Program.from_dict(model).to_dict(), model)
        child = Program()
        child.variables.integer('private')
        child.led.off()
        with self.assertRaises(ValueError): flow.when_digital(2, 0, then=child)
        unchanged = Program()
        unchanged.led.off()
        original = unchanged.to_dict()
        with self.assertRaises(ValueError): unchanged.when_digital(2, 0, then=yes, otherwise=child)
        self.assertEqual(unchanged.to_dict(), original)

    def test_variable_declarations_strict_ranges_and_duplicates(self):
        for options in ({'start': True}, {'start': 1.0}, {'start': -(2**63)-1},
                        {'start': 2**63}, {'step': True}, {'step': -(2**31)-1},
                        {'step': 2**31}, {'step': 1}, {'step': -1, 'interval': 0},
                        {'interval': True}, {'interval': .049}, {'interval': 61},
                        {'interval': 10**1000}, {'interval': float('nan')}, {'interval': float('inf')}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                screen_flow().variables.integer('count', **options)
        flow = screen_flow()
        for i in range(8): flow.variables.integer(f'v{i}', start=i, step=-1 if i else 0, interval=.1)
        with self.assertRaises(ValueError): flow.variables.integer('v0')
        with self.assertRaises(ValueError): flow.variables.integer('overflow')
        self.assertEqual(len(flow.to_dict()['variables']), 8)
        for name in ('1count', '', 'x'*25, '中文', True):
            with self.assertRaises(ValueError): screen_flow().variables.integer(name)

    def test_page_numbers_ids_count_and_dynamic_region_overlap(self):
        flow = screen_flow()
        flow.variables.integer('count')
        for number in range(1, 9): flow.pages.define(number, lambda page: page.display.fill('black'))
        self.assertEqual(flow.to_dict()['pages'][-1]['id'], 'page8')
        for page_id in (0, 9, True, '', 'with spaces'):
            with self.assertRaises(ValueError): flow.pages.show(page_id)
        with self.assertRaises(ValueError): flow.pages.define('ninth', lambda page: page.display.fill())
        def overlaps(page):
            page.display.value('count', x=0, y=0, width=14, height=16)
            page.display.value('count', x=7, y=0, width=14, height=16)
        with self.assertRaises(ValueError): flow.pages.define(1, overlaps, replace=True)
        def adjacent(page):
            page.display.value('count', x=0, y=0, width=7, height=16)
            page.display.value('count', x=7, y=0, width=7, height=16)
        flow.pages.define(1, adjacent, replace=True)
        for options in ({'width': 6}, {'height': 15}, {'x': 159, 'width': 7}, {'y': 120}, {'width': True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                flow.pages.define(1, lambda page: page.display.value('count', **options), replace=True)

    def test_defaults_are_opt_in_atomic_and_editable(self):
        flow = screen_flow()
        self.assertEqual(flow.to_dict()['schema_version'], 1)
        flow.variables.integer('count', step=1, interval=1)
        flow.pages.defaults(variable='count', title='我的小助手', status='等待按键')
        model = flow.to_dict()
        self.assertEqual([p['id'] for p in model['pages']], ['page1', 'page2', 'page3'])
        self.assertEqual(model['pages'][0]['steps'][1]['args']['text'], '我的小助手')
        self.assertEqual(model['pages'][2]['steps'][-1]['op'], 'display.value')
        self.assertNotIn('pages.show', [step['op'] for step in model['steps']])
        with self.assertRaises(ValueError): flow.pages.defaults()
        self.assertEqual(flow.to_dict(), model)
        flow.pages.define(2, lambda page: page.display.text('自定义第二页'), replace=True)
        self.assertEqual(flow.to_dict()['pages'][1]['steps'][0]['args']['text'], '自定义第二页')
        plain = screen_flow()
        before = plain.to_dict()
        with self.assertRaises(ValueError): plain.pages.defaults(variable='unknown')
        self.assertEqual(plain.to_dict(), before)
        plain.pages.defaults()
        self.assertEqual(plain.to_dict()['pages'][2]['steps'][-1]['args']['text'], '暂无数据')
        with self.assertRaises(ValueError): Program().pages.defaults()

    def test_all_pages_and_branches_share_step_and_byte_budgets(self):
        flow = screen_flow()
        def page(page):
            for _ in range(63): page.display.fill()
        flow.pages.define(1, page)
        self.assertEqual(len(flow.to_dict()['pages'][0]['steps']), 63)
        flow.pages.show(1)
        with self.assertRaises(ValueError): flow.to_dict()
        oversized = screen_flow()
        with self.assertRaises(ValueError):
            oversized.pages.define(1, lambda page: [page.display.text('中'*60) for _ in range(16)])
        self.assertEqual(oversized.to_dict()['schema_version'], 1)
        condition = Program()
        condition.pages.show(1)
        for _ in range(5):
            root = Program()
            root.when_variable('count', '==', 0, then=condition)
            condition = root
        value = dynamic_flow().to_dict()
        value['steps'].extend(condition._steps)
        with self.assertRaises(ValueError): Program.from_dict(value)

    def test_downloaded_models_reject_unknown_fields_operations_and_references(self):
        original = dynamic_flow().to_dict()
        edits = (
            lambda m: m.update(extra=1),
            lambda m: m['variables'][0].update(interval_ms=True),
            lambda m: m['variables'][0].update(interval_ms=1),
            lambda m: m['variables'][0].update(step=2**31),
            lambda m: m['variables'].append(copy.deepcopy(m['variables'][0])),
            lambda m: m['pages'].append(copy.deepcopy(m['pages'][0])),
            lambda m: m['pages'][0]['steps'][0].update(op='python.exec'),
            lambda m: m['pages'][0]['steps'][-1]['args'].update(name='missing'),
            lambda m: m['steps'][-1]['args'].update(id='missing'),
            lambda m: m['pages'][0]['steps'][-1]['args'].update(width=True),
            lambda m: m['pages'][0]['steps'][-1]['args'].update(background=65536),
        )
        for edit in edits:
            invalid = copy.deepcopy(original)
            edit(invalid)
            with self.subTest(edit=edit), self.assertRaises(ValueError): Program.from_dict(invalid)
        unknown = screen_flow()
        unknown.variables.set('missing', 1)
        with self.assertRaises(ValueError): unknown.to_dict()
        bound = screen_flow()
        with self.assertRaises(ValueError): bound.pages.define(1, lambda p: p.display.value('missing'))
        mixed = dynamic_flow()
        mixed.display.counter()
        with self.assertRaises(ValueError): mixed.to_dict()


class PageProgramSDKTests(unittest.TestCase):
    def setUp(self):
        def mutate(request, result):
            if request['op'] == 'device.info':
                result['data']['capabilities'].update(standalone_program=True, standalone_page_program=True)
            return result
        self.wire = ScriptTransport(mutate=mutate)
        self.robot = Robot(transport=self.wire, heartbeat_interval=None)
        self.addCleanup(self.robot.close)

    def test_old_firmware_refuses_before_any_io_and_old_program_still_saves(self):
        self.robot._info['capabilities']['standalone_page_program'] = False
        before = len(self.wire.requests)
        with self.assertRaises(UnsupportedCapability): self.robot.program.save(dynamic_flow(), autostart=True)
        self.assertEqual(len(self.wire.requests), before)
        old = Program()
        old.led.off()
        self.robot.program.save(old)
        self.assertEqual(self.wire.requests[-2]['args']['program']['schema_version'], 1)

    def test_save_loop_and_autostart_keep_one_maintenance_sequence(self):
        for loop in (False, True):
            self.robot.program.save(dynamic_flow(), loop=loop, autostart=True)
            self.assertEqual([r['op'] for r in self.wire.requests[-3:]],
                             ['maintenance.enter', 'program.save', 'maintenance.exit'])
            self.assertEqual(self.wire.requests[-2]['args']['loop'], loop)

    def test_download_validates_schema2_and_metadata(self):
        model = dynamic_flow().to_dict()
        def mutate(request, result):
            if request['op'] == 'program.download':
                result['data'] = dict(program=model, enabled=True, loop=False)
            return result
        self.wire.mutate = mutate
        self.assertEqual(self.robot.program.download()['program'], model)
        model['pages'][0]['steps'][0]['op'] = 'audio.play'
        with self.assertRaises(ProtocolError): self.robot.program.download()


if __name__ == '__main__':
    unittest.main()
