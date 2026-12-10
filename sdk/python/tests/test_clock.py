"""Board-owned SNTP settings, status provenance and SDK validation."""
import copy
import unittest

from ai_robot import ProtocolError, Robot, UnsupportedCapability
from ai_robot.clock import Clock
from test_sdk import ScriptTransport


def snapshot(**updates):
    value = dict(enabled=True, timezone_minutes=480, server='ntp.aliyun.com',
                 saved=True, valid=False, source='none', epoch=0, local='',
                 uptime_ms=1234, connected=False, sync_pending=True, error='')
    value.update(updates)
    return value


class ClockSDKTests(unittest.TestCase):
    def connect(self, capabilities=True, status=None):
        def mutate(request, response):
            if request['op'] == 'device.info':
                response['data']['capabilities']['network_clock'] = capabilities
            elif request['op'].startswith('clock.'):
                response['data'] = copy.deepcopy(status if status is not None else snapshot())
                if request['op'] == 'clock.configure': response['data'].update(request['args'])
            return response
        wire = ScriptTransport(mutate=mutate)
        robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(robot.close)
        return Clock(robot), robot, wire

    def test_configure_persists_only_explicit_settings_and_sync_is_nonblocking_request(self):
        clock, _, wire = self.connect()
        result = clock.configure()
        self.assertTrue(result['saved'])
        self.assertEqual(wire.requests[-1]['args'],
                         dict(enabled=True, timezone_minutes=480, server='ntp.aliyun.com'))
        clock.configure(enabled=False, timezone_minutes=-210, server='time.example.org')
        self.assertEqual(wire.requests[-1]['args']['timezone_minutes'], -210)
        clock.sync()
        self.assertEqual(wire.requests[-1]['op'], 'clock.sync')
        self.assertEqual(wire.requests[-1]['args'], {})

    def test_invalid_parameters_never_send_requests(self):
        clock, _, wire = self.connect()
        for options in ({'enabled': 1}, {'enabled': None}, {'timezone_minutes': True},
                        {'timezone_minutes': 480.0}, {'timezone_minutes': -721},
                        {'timezone_minutes': 841}, {'server': ''}, {'server': None},
                        {'server': 'https://ntp.aliyun.com'}, {'server': 'a b'},
                        {'server': 'localhost:123'}, {'server': 'a\0b'},
                        {'server': '中.example'}, {'server': '-host.example'},
                        {'server': 'host-.example'}, {'server': 'a'*64 + '.org'},
                        {'server': 'a.' * 65}):
            with self.subTest(options=options):
                before = len(wire.requests)
                with self.assertRaises(ValueError): clock.configure(**options)
                self.assertEqual(len(wire.requests), before)

    def test_old_firmware_refuses_all_clock_operations_before_io(self):
        for capability in (False, 1, None):
            clock, _, wire = self.connect(capability)
            before = len(wire.requests)
            for operation in (clock.status, clock.configure, clock.sync):
                with self.assertRaises(UnsupportedCapability): operation()
            self.assertEqual(len(wire.requests), before)

    def test_status_keeps_utc_epoch_separate_from_local_timezone_and_uptime64(self):
        data = snapshot(valid=True, source='ntp', epoch=1796212800,
                        local='2026-12-02T20:00:00', connected=True,
                        sync_pending=False, uptime_ms=2**40)
        clock, _, wire = self.connect(status=data)
        self.assertEqual(clock.status(), data)
        self.assertEqual(wire.requests[-1]['op'], 'clock.status')

    def test_invalid_or_forged_status_is_not_reported_as_ntp_success(self):
        for updates in ({'valid': 1}, {'saved': 1}, {'epoch': True}, {'epoch': -1},
                        {'valid': True, 'source': 'none'}, {'source': 'ntp'},
                        {'valid': True, 'source': 'ntp', 'epoch': 1796212800, 'local': 'wrong'},
                        {'uptime_ms': -1}, {'uptime_ms': 1.5}, {'timezone_minutes': True},
                        {'server': 'bad host'}, {'connected': 1}, {'sync_pending': 1},
                        {'error': None}):
            with self.subTest(updates=updates):
                clock, _, _ = self.connect(status=snapshot(**updates))
                with self.assertRaises(ProtocolError): clock.status()


if __name__ == '__main__':
    unittest.main()
