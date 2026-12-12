"""A plan is checked in full before any hardware action; replies aren't optics."""
import copy
import threading
import unittest
from unittest.mock import patch

from ai_robot.actions import ActionExecutor, HardwareBindings
from ai_robot import ConnectionLostError, RequestTimeout


class Device:
    def __init__(self):
        self._closed = self._closing = self._read_only = False
        self._session = 'session-a'
        self.boot = 'boot-a'
        self.calls = []
        self.fail = None
        self.status = {'session_active': True, 'maintenance': False,
                       'program': {'running': False, 'cleanup_required': False},
                       'audio': {'recording': False, 'playing': False},
                       'gpio': [{'pin':1,'mode':'input'}],
                       'display': {'active': True, 'width': 160, 'height': 128}}
        self.mapping = {'servos': [{'name': 'arm', 'min_angle': 40, 'max_angle': 120}],
                        'display': {'panel':'test','sck':10,'mosi':11,'rotation':1}}
        self.led = self.servo = self.display = self.adc = self

    def get_info(self):
        if self._closed: raise ConnectionLostError('closed')
        return {'boot_id': self.boot, 'capabilities': {
            'builtin_led': True, 'servo': True, 'display': True, 'adc': True}}

    def get_status(self): return copy.deepcopy(self.status)
    def list_pins(self): return [{'pin':1,'adc':True,'reserved':False,'owner':'gpio'}]
    def config_get(self): return {'session_config': copy.deepcopy(self.mapping)}
    @property
    def config(self):
        class Config:
            def __init__(self, device): self.device = device
            def get(self): return self.device.config_get()
        return Config(self)
    def _call(self, name, *args, **kwargs):
        self.calls.append((name, args, kwargs))
        if self.fail == name: raise RequestTimeout('uncertain')
        return {'state': 'commanded', 'physical_verified': False}
    def color(self, *a, **k): return self._call('light', *a, **k)
    def move(self, *a, **k): return self._call('servo', *a, **k)
    def text(self, *a, **k): return self._call('text', *a, **k)
    def read(self, *a, **k): self._call('read_sensor', *a, **k); return 2048


def plan(*actions): return {'reply': 'test', 'actions': list(actions)}


class ActionTests(unittest.TestCase):
    def setUp(self):
        self.device = Device()
        self.executor = ActionExecutor(self.device, bindings=HardwareBindings(
            servo_name='arm', servo_min_angle=40, servo_max_angle=120,
            adc_pin=1, screen=True))

    def test_full_validation_rejects_bad_last_action_without_output(self):
        with self.assertRaises(ValueError):
            self.executor.prepare(plan({'action':'light','color':'blue'},
                                       {'action':'servo','angle':130}))
        self.assertEqual(self.device.calls, [])

    def test_explicit_confirmation_and_one_use(self):
        ticket = self.executor.prepare(plan({'action':'light','color':'blue'}))
        self.assertEqual(self.device.calls, [])
        with self.assertRaises(ValueError): self.executor.execute(ticket)
        report = self.executor.execute(ticket, confirmed=True).to_dict()
        self.assertTrue(report['ok'])
        self.assertIs(report['physical_verified'], False)
        self.assertEqual(report['steps'][0]['status'], 'acknowledged')
        with self.assertRaises(ValueError): self.executor.execute(ticket, confirmed=True)
        self.assertEqual(len(self.device.calls), 1)

    def test_timeout_stops_remaining_and_does_not_retry(self):
        self.device.fail = 'servo'
        ticket = self.executor.prepare(plan({'action':'light','color':'green'},
            {'action':'servo','angle':90},{'action':'show_text','text':'done'}))
        report = self.executor.execute(ticket, confirmed=True).to_dict()
        self.assertFalse(report['ok'])
        self.assertEqual([s['status'] for s in report['steps']],
                         ['acknowledged','unknown','not_sent'])
        self.assertEqual([c[0] for c in self.device.calls], ['light','servo'])

    def test_changed_mapping_invalidates_entire_plan(self):
        ticket = self.executor.prepare(plan({'action':'light','color':'green'},
                                            {'action':'servo','angle':90}))
        self.device.mapping['servos'][0]['max_angle'] = 80
        with self.assertRaises(ValueError): self.executor.execute(ticket, confirmed=True)
        self.assertEqual(self.device.calls, [])

    def test_same_size_screen_remapping_rejects_old_ticket(self):
        ticket=self.executor.prepare(plan({'action':'show_text','text':'hello'}))
        self.device.mapping['display']['sck']=12
        with self.assertRaises(ValueError): self.executor.execute(ticket,confirmed=True)
        self.assertEqual(self.device.calls, [])

    def test_closed_rebooted_or_cancelled_results_cannot_act(self):
        for mode in ['closed', 'reboot', 'invalidate']:
            with self.subTest(mode=mode):
                self.setUp()
                ticket = self.executor.prepare(plan({'action':'light','color':'blue'}))
                if mode == 'closed': self.device._closed = True
                elif mode == 'reboot': self.device.boot = 'boot-b'
                else: self.executor.invalidate()
                with self.assertRaises((ValueError, ConnectionLostError)):
                    self.executor.execute(ticket, confirmed=True)
                self.assertEqual(self.device.calls, [])

    def test_ticket_age_and_cross_executor_rejected(self):
        ticket = self.executor.prepare(plan({'action':'light','color':'blue'}))
        other = ActionExecutor(self.device)
        with self.assertRaises(ValueError): other.execute(ticket, confirmed=True)
        with patch('ai_robot.actions.monotonic', return_value=ticket.created_at+31):
            with self.assertRaises(ValueError): self.executor.execute(ticket, confirmed=True)
        self.assertEqual(self.device.calls, [])

    def test_program_and_inactive_screen_rejected_before_rgb(self):
        for state in ['program', 'screen']:
            with self.subTest(state=state):
                self.setUp()
                if state == 'program': self.device.status['program']['running'] = True
                else: self.device.status['display']['active'] = False
                with self.assertRaises(ValueError):
                    self.executor.prepare(plan({'action':'light','color':'blue'},
                        {'action':'show_text','text':'hello'}))
                self.assertEqual(self.device.calls, [])

    def test_sensor_result_is_read_from_same_device(self):
        ticket = self.executor.prepare(plan({'action':'read_sensor'}))
        report = self.executor.execute(ticket, confirmed=True).to_dict()
        self.assertEqual(report['steps'][0]['result']['value'], 2048)

    def test_robot_actions_only_format_uses_same_validation(self):
        ticket = self.executor.prepare({'actions':[{'action':'light','color':'red'}]})
        self.assertTrue(self.executor.execute(ticket,confirmed=True).ok)
        with self.assertRaises(ValueError):
            self.executor.prepare('{"actions":[],"actions":[]}')

    def test_adc_output_mode_rejects_before_light(self):
        self.device.status['gpio'][0]['mode'] = 'output'
        with self.assertRaises(ValueError):
            self.executor.prepare(plan({'action':'light','color':'blue'}, {'action':'read_sensor'}))
        self.assertEqual(self.device.calls, [])

    def test_binding_types_and_disabled_tools(self):
        for kwargs in [{'adc_pin': True},{'brightness':33},{'screen':1}]:
            with self.assertRaises(ValueError): HardwareBindings(**kwargs)
        executor = ActionExecutor(self.device, allowed_tools=('read_sensor',))
        with self.assertRaises(ValueError):
            executor.prepare(plan({'action':'light','color':'red'}))

    def test_cancel_during_prepare_does_not_resurrect_a_ticket(self):
        entered, release = threading.Event(), threading.Event()
        original = self.device.get_status
        def slow_status():
            entered.set()
            if not release.wait(2): raise RuntimeError('test synchronization failed')
            return original()
        self.device.get_status = slow_status
        errors, tickets = [], []
        def prepare():
            try: tickets.append(self.executor.prepare(plan({'action':'light','color':'blue'})))
            except Exception as e: errors.append(e)
        thread=threading.Thread(target=prepare)
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            self.executor.invalidate()
        finally:
            release.set(); thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(tickets, [])
        self.assertIsInstance(errors[0],ValueError)
        self.assertEqual(self.device.calls, [])


if __name__ == '__main__': unittest.main()
