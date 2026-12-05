"""Combined example on the production native core with synthetic cloud/network IO."""
import json
import os
from pathlib import Path
import runpy
import tempfile
import threading
from time import sleep
from types import SimpleNamespace
import unittest

from ai_robot import AudioClip, Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE'), 'production native executable required')
class IntegratedExampleTests(unittest.TestCase):
    def test_usb_failure_waits_for_inflight_post_and_preserves_late_job_id(self):
        root = Path(__file__).resolve().parents[3]
        module = runpy.run_path(str(root / 'examples/portable/28_ai_pages_clock.py'))
        entered, release, stopped = threading.Event(), threading.Event(), threading.Event()
        state = dict(closed=False, posts=0, waits=0)
        robot = SimpleNamespace()
        robot.get_info = lambda: dict(firmware_version='simulated', boot_id='same', capabilities=dict(
            standalone_interactive_program=True, program_clock=True, network_clock=True))
        def program_info():
            if entered.is_set(): raise OSError('synthetic USB failure')
            return dict(saved=False, running=True, interactive=True, error='', page='status', variables={'elapsed': 0})
        robot.program = SimpleNamespace(info=program_info, save=lambda *a, **k: None,
            start=lambda **k: None, download=lambda: {'synthetic': True},
            set_page_text=lambda *a: None, show_page=lambda *a: None, stop=stopped.set)
        robot.wifi = SimpleNamespace(provision=lambda *a, **k: dict(state='connected', saved=True))
        robot.clock = SimpleNamespace(configure=lambda **k: None, status=lambda: dict(valid=True))
        robot.audio = SimpleNamespace(set=lambda **k: None, info=lambda: {})
        robot.start = lambda: None
        class Session:
            def __enter__(self): return robot
            def __exit__(self, *args): state['closed'] = True
        class Cloud:
            def __init__(self, *a, **k): pass
            def submit_text(self, text):
                state['posts'] += 1; entered.set(); release.wait(5)
                return 'late-job'
            def wait_job(self, *a, **k):
                state['waits'] += 1
                raise AssertionError('cancelled submission must not start polling')
        errors = []
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            ai, wifi = folder/'ai.json', folder/'wifi.json'
            ai.write_text(json.dumps(dict(url='https://example.invalid', device_id='synthetic', token='synthetic')))
            wifi.write_text(json.dumps(dict(ssid='synthetic', password='synthetic')))
            options = SimpleNamespace(port='SIMULATED', report_dir=str(folder/'report'), ai_config=str(ai), wifi_config=str(wifi))
            execute = module['run']; execute.__globals__['sleep'] = lambda seconds: None
            def harness():
                try: execute(options, robot_factory=lambda **kw: Session(), voice_factory=Cloud)
                except Exception as error: errors.append(error)
            thread = threading.Thread(target=harness)
            thread.start()
            try:
                self.assertTrue(entered.wait(3))
                self.assertTrue(stopped.wait(3))
                self.assertTrue(thread.is_alive())
                self.assertFalse(state['closed'])
            finally:
                release.set(); thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertTrue(state['closed'])
            self.assertEqual((state['posts'], state['waits']), (1, 0))
            self.assertIsInstance(errors[0], OSError)
            report = json.loads((folder/'report/report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['jobs'][0]['job_id'], 'late-job')

    def test_two_posts_real_program_pages_speech_and_saved_model_share_one_connection(self):
        root = Path(__file__).resolve().parents[3]
        module = runpy.run_path(str(root / 'examples/portable/28_ai_pages_clock.py'))
        opened, submitted = [], []
        clock_status = dict(enabled=True, saved=True, valid=True, source='ntp', epoch=1796212800,
                            local='2026-12-02T20:00:00', timezone_minutes=480, server='ntp.aliyun.com',
                            uptime_ms=100, connected=True, sync_pending=False, error='')

        def factory(**options):
            robot = Robot(transport=ProcessTransport(os.environ['AI_MAKER_NATIVE']), heartbeat_interval=None)
            get_info = robot.get_info
            def simulated_info():
                info = get_info()
                info['capabilities']['network_clock'] = True
                return info
            robot.get_info = simulated_info
            robot.wifi.provision = lambda *args, **kw: dict(state='connected', saved=True, ssid='synthetic', ip='192.0.2.1')
            robot.wifi.status = lambda: dict(state='connected', saved=True, ssid='synthetic', ip='192.0.2.1')
            robot.clock.configure = lambda **kw: dict(clock_status)
            robot.clock.status = lambda: dict(clock_status)
            opened.append(robot)
            return robot

        class Cloud:
            def __init__(self, *args, **kwargs): pass
            def submit_text(self, question):
                submitted.append(question)
                return f'job-{len(submitted)}'
            def wait_job(self, job, *, on_segment, **kwargs):
                on_segment(0, '这是模拟回答。', AudioClip.tone(440, seconds=.03))
                return SimpleNamespace(answer_text='这是模拟回答。')

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            ai, wifi = folder/'ai.json', folder/'wifi.json'
            ai.write_text(json.dumps(dict(url='https://example.invalid', device_id='synthetic', token='synthetic')))
            wifi.write_text(json.dumps(dict(ssid='synthetic', password='synthetic')))
            options = SimpleNamespace(port='SIMULATED', report_dir=str(folder/'report'),
                                      ai_config=str(ai), wifi_config=str(wifi))
            execute = module['run']
            execute.__globals__['sleep'] = lambda seconds: sleep(min(0.05, seconds))
            report = execute(options, robot_factory=factory, voice_factory=Cloud)
            self.assertEqual(submitted, list(module['QUESTIONS']))
            self.assertEqual(len(opened), 1)
            self.assertTrue(opened[0]._closed)
            self.assertTrue(report['passed'])
            self.assertTrue(report['program_unchanged_during_run'])
            self.assertEqual({e['page'] for e in report['events']}, {'question', 'thinking', 'answer', 'status'})
            for job in report['jobs']:
                self.assertEqual(len(job['segments']), 1)
                self.assertEqual(job['segments'][0]['written_bytes'], 960)
            self.assertEqual(len(list((folder/'report').glob('reply_*.wav'))), 2)
            self.assertNotIn('token', (folder/'report/report.json').read_text(encoding='utf-8'))


if __name__ == '__main__': unittest.main()
