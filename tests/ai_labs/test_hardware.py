import unittest
import threading
import queue
from types import SimpleNamespace


class DevicePart:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def set(self, *args, **kwargs):
        self.log.append((self.name + '.set', args, kwargs))

    def read(self, pin):
        self.log.append((self.name + '.read', pin))
        return 1234


class FakeRobot:
    def __init__(self, **kwargs):
        self.log = [('open', kwargs)]
        for name in ('analog', 'adc', 'servo', 'display', 'audio'):
            setattr(self, name, DevicePart(self.log, name))

    def get_info(self):
        return {'capabilities': {'session_pin_claims': True}}

    def start(self):
        self.log.append(('start',))

    def close(self):
        self.log.append(('close',))


class FakeExecutor:
    def __init__(self, robot, **kwargs):
        self.robot = robot

    def prepare(self, plan):
        return plan

    def execute(self, ticket, *, confirmed=False):
        self.robot.log.append(('execute', ticket, confirmed))
        return 'report'

    def invalidate(self):
        self.robot.log.append(('invalidate',))

    def close(self):
        self.robot.log.append(('executor.close',))


class HardwareTests(unittest.TestCase):
    def connection(self):
        from ai_maker_labs.hardware import HardwareConnection
        return HardwareConnection(robot_factory=FakeRobot, executor_factory=FakeExecutor,
                                  bindings_factory=lambda **values: values)

    def test_no_port_opens_before_explicit_connect_and_single_session_is_shared(self):
        from ai_maker_labs.hardware import HardwareConfig
        link = self.connection()
        self.assertFalse(link.connected)
        link.connect(HardwareConfig(port='COM9', adc_pin=1))
        robot = link.robot
        self.assertEqual(link.read_adc(), 1234)
        with self.assertRaises(ValueError):
            link.connect(HardwareConfig(port='COM10'))
        self.assertIs(link.robot, robot)
        self.assertEqual(sum(row[0] == 'open' for row in robot.log), 1)
        link.disconnect()
        self.assertFalse(link.connected)
        self.assertEqual(robot.log[-1], ('close',))

    def test_execution_requires_explicit_confirmation_and_disconnect_invalidates(self):
        from ai_maker_labs.hardware import HardwareConfig
        link = self.connection()
        link.connect(HardwareConfig(port='COM9'))
        with self.assertRaises(ValueError):
            link.execute({'reply': '', 'actions': []})
        self.assertFalse(any(row[0] == 'execute' for row in link.robot.log))
        self.assertEqual(link.execute({'reply': '', 'actions': []}, confirmed=True), 'report')
        link.disconnect()
        with self.assertRaises(ValueError):
            link.read_adc()

    def test_invalid_configuration_never_opens_device(self):
        from ai_maker_labs.hardware import HardwareConfig
        link = self.connection()
        with self.assertRaises(ValueError):
            link.connect(HardwareConfig(port='', adc_pin=True))
        self.assertFalse(link.connected)

    def test_disconnect_during_connect_releases_late_session(self):
        from ai_maker_labs.hardware import HardwareConfig, HardwareConnection
        entered, proceed = threading.Event(), threading.Event()
        robots = []
        class SlowRobot(FakeRobot):
            def start(self):
                entered.set()
                if not proceed.wait(2):
                    raise TimeoutError('test synchronization failed')
                super().start()
        def factory(**values):
            robot = SlowRobot(**values)
            robots.append(robot)
            return robot
        link = HardwareConnection(robot_factory=factory,executor_factory=FakeExecutor,
                                  bindings_factory=lambda **values:values)
        errors = []
        def connect():
            try:link.connect(HardwareConfig(port='COM9'))
            except ValueError as failure:errors.append(str(failure))
        worker = threading.Thread(target=connect)
        worker.start()
        self.assertTrue(entered.wait(1))
        link.disconnect()
        proceed.set()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)
        self.assertFalse(link.connected)
        self.assertEqual(robots[0].log[-1], ('close',))

    def test_async_release_invalidates_immediately_and_blocks_reconnect(self):
        from ai_maker_labs.hardware import HardwareConfig, HardwareConnection
        entered, proceed = threading.Event(), threading.Event()
        class SlowCloseRobot(FakeRobot):
            def close(self):
                entered.set()
                if not proceed.wait(2):
                    raise TimeoutError('test synchronization failed')
                super().close()
        link = HardwareConnection(robot_factory=SlowCloseRobot,executor_factory=FakeExecutor,
                                  bindings_factory=lambda **values:values)
        link.connect(HardwareConfig(port='COM9'))
        robot, generation = link.robot, link.generation
        try:
            worker = link.begin_disconnect()
            self.assertTrue(entered.wait(1))
            self.assertFalse(worker.daemon)
            self.assertFalse(link.connected)
            self.assertTrue(link.releasing)
            self.assertGreater(link.generation,generation)
            self.assertTrue(any(row[0]=='invalidate' for row in robot.log))
            with self.assertRaises(ValueError):
                link.connect(HardwareConfig(port='COM10'))
            with self.assertRaises(ValueError):
                link.execute_prepared('old-ticket',confirmed=True)
        finally:
            proceed.set()
            if 'worker' in locals():worker.join(2)
        self.assertFalse(link.releasing)
        self.assertEqual(robot.log[-1],('close',))

    def test_panel_disconnect_and_close_return_while_release_runs_and_discard_late_result(self):
        from ai_maker_labs.hardware import HardwareConfig, HardwareConnection
        from ai_maker_labs.hardware_panel import HardwarePanel
        entered, proceed = threading.Event(), threading.Event()
        class SlowCloseRobot(FakeRobot):
            def close(self):
                entered.set()
                if not proceed.wait(2):raise TimeoutError('test synchronization failed')
                super().close()
        link = HardwareConnection(robot_factory=SlowCloseRobot,executor_factory=FakeExecutor,
                                  bindings_factory=lambda **values:values)
        link.connect(HardwareConfig(port='COM9'))
        old_generation = link.generation
        state = {'late_callback':False,'window_alive':True,'connect_state':None}
        events = queue.Queue()
        events.put((old_generation, lambda value:state.update(late_callback=True),1234,None))
        panel = SimpleNamespace(
            link=link,alive=True,busy=True,events=events,
            status=SimpleNamespace(set=lambda value:None),
            connect_button=SimpleNamespace(configure=lambda **values:state.update(connect_state=values.get('state'))),
            disconnect_button=SimpleNamespace(configure=lambda **values:None),
            window=SimpleNamespace(after=lambda *args:None,winfo_exists=lambda:state['window_alive'],
                                   destroy=lambda:state.update(window_alive=False)),
            connected=lambda value:None,error=lambda value:self.fail(str(value)),write=lambda value:None,
            poll=lambda:None,
        )
        worker = None
        try:
            HardwarePanel.disconnect(panel)
            worker = link.begin_disconnect()
            self.assertTrue(entered.wait(1))
            self.assertTrue(link.releasing)
            self.assertEqual(state['connect_state'],'disabled')
            HardwarePanel.poll(panel)
            self.assertFalse(state['late_callback'])
            HardwarePanel.close(panel)
            self.assertFalse(panel.alive)
            self.assertFalse(state['window_alive'])
            self.assertTrue(link.releasing)
            worker = link.begin_disconnect()
            self.assertFalse(worker.daemon)
        finally:
            proceed.set()
            if worker is not None:worker.join(2)

    def test_cancelled_queued_connect_does_not_open_a_port(self):
        from ai_maker_labs.hardware import HardwareConfig
        link = self.connection()
        generation = link.generation
        link.disconnect()
        with self.assertRaises(ValueError):
            link.connect(HardwareConfig(port='COM9'),expected_generation=generation)
        self.assertFalse(link.connected)


if __name__ == '__main__':
    unittest.main()
