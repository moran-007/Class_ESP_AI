"""Restore-and-reboot SDK boundaries, without serial ports or real NVS."""
import copy
import threading
import unittest
from unittest.mock import patch

from ai_robot import (
    ConnectionLostError, DeviceError, ProtocolError, RequestTimeout,
    Robot, UnsupportedCapability,
)
from test_sdk import ScriptTransport, response


class RestoreTransport(ScriptTransport):
    def __init__(self, restore_reply=None, *, capabilities=None):
        self.close_count = 0
        self.restore_reply = restore_reply
        self.capabilities = dict(restore_defaults=True, recovery_boot=True, standalone_program=True)
        if capabilities is not None: self.capabilities.update(capabilities)
        super().__init__(mutate=self.reply)

    def reply(self, request, result):
        if request['op'] == 'device.info':
            result['data']['capabilities'].update(self.capabilities)
        if request['op'] == 'device.restore_defaults':
            if self.restore_reply is not None: return self.restore_reply(request, result)
            result['data'] = dict(restored=True, **request['args'], reboot_scheduled=True)
        return result

    def close(self):
        self.close_count += 1
        super().close()


class RestoreDefaultsTests(unittest.TestCase):
    def connect(self, wire=None, *, heartbeat_interval=None, **options):
        wire = wire or RestoreTransport()
        robot = Robot(transport=wire, heartbeat_interval=heartbeat_interval, timeout=.05, **options)
        self.addCleanup(robot.close)
        return robot, wire

    def test_default_and_optional_restore_request_then_local_close_only(self):
        for options in ({}, {'keep_wifi': True}, {'boot_original': True},
                        {'keep_wifi': True, 'boot_original': True}):
            with self.subTest(options=options):
                wire = RestoreTransport()
                with Robot(transport=wire, heartbeat_interval=None) as robot:
                    before = len(wire.requests)
                    result = robot.restore_defaults(**options)
                    expected = dict(keep_wifi=options.get('keep_wifi', False),
                                    boot_original=options.get('boot_original', False))
                    self.assertEqual(result, dict(restored=True, **expected, reboot_scheduled=True))
                    self.assertEqual(wire.requests[before:][0]['op'], 'device.restore_defaults')
                    self.assertEqual(wire.requests[before:][0]['args'], expected)
                    self.assertEqual(len(wire.requests), before + 1)
                    self.assertTrue(wire.closed)
                    self.assertTrue(robot._closed)
                    with self.assertRaises(ConnectionLostError): robot.get_status()
                robot.close()
                self.assertEqual(wire.close_count, 1)
                self.assertNotIn('session.close', [r['op'] for r in wire.requests])
                self.assertNotIn('outputs.stop', [r['op'] for r in wire.requests])

    def test_strict_booleans_capabilities_and_read_only_reject_without_io(self):
        robot, wire = self.connect()
        for key in ('keep_wifi', 'boot_original'):
            for value in (0, 1, None, 'true', [], {}):
                with self.subTest(key=key, value=value):
                    before = len(wire.requests)
                    with self.assertRaises(ValueError): robot.restore_defaults(**{key: value})
                    self.assertEqual(len(wire.requests), before)
                    self.assertFalse(wire.closed)
        for capabilities, options in (({'restore_defaults': False}, {}),
                                       ({'restore_defaults': 1}, {}),
                                       ({'recovery_boot': False}, {'boot_original': True}),
                                       ({'recovery_boot': 1}, {'boot_original': True})):
            other, transport = self.connect(RestoreTransport(capabilities=capabilities))
            before = len(transport.requests)
            with self.assertRaises(UnsupportedCapability): other.restore_defaults(**options)
            self.assertEqual(len(transport.requests), before)
            self.assertFalse(transport.closed)
        readonly, transport = self.connect(read_only=True)
        before = len(transport.requests)
        with self.assertRaises(UnsupportedCapability): readonly.restore_defaults()
        self.assertEqual(len(transport.requests), before)
        self.assertFalse(transport.closed)

    def test_program_recording_and_begin_in_progress_reject_without_cancel_or_io(self):
        robot, wire = self.connect()
        robot.program.begin()
        before = len(wire.requests)
        recording = robot.program._recording
        with self.assertRaises(ValueError): robot.restore_defaults()
        self.assertIs(robot.program._recording, recording)
        self.assertEqual(len(wire.requests), before)
        robot.program.cancel()
        robot.program._beginning = True
        try:
            with self.assertRaises(ValueError): robot.restore_defaults()
            self.assertTrue(robot.program._beginning)
            self.assertEqual(len(wire.requests), before)
        finally:
            robot.program._beginning = False

    def test_ai_capture_or_talk_in_progress_reject_without_io(self):
        robot, wire = self.connect()
        capturing = threading.Event()
        def capture(keep_recording, **kwargs):
            capturing.set()
            while keep_recording(): threading.Event().wait(.001)
            return None
        with (patch.object(robot.ai, '_check_audio', return_value=object()),
              patch.object(robot.audio, 'record_while', side_effect=capture)):
            robot.ai.start_recording()
            self.assertTrue(capturing.wait(.5))
            before = len(wire.requests)
            with self.assertRaises(ValueError): robot.restore_defaults()
            self.assertEqual(len(wire.requests), before)
            self.assertFalse(wire.closed)
            robot.ai.cancel_recording()
        robot.ai._talking = True
        try:
            with self.assertRaises(ValueError): robot.restore_defaults()
            self.assertEqual(len(wire.requests), before)
        finally:
            robot.ai._talking = False

    def test_timeout_has_unknown_outcome_no_retry_and_no_close_rpc(self):
        robot, wire = self.connect(RestoreTransport(restore_reply=lambda request, result: None))
        before = len(wire.requests)
        with self.assertRaises(RequestTimeout): robot.restore_defaults()
        self.assertTrue(wire.closed)
        self.assertEqual([r['op'] for r in wire.requests[before:]], ['device.restore_defaults'])
        robot.close()
        self.assertEqual(wire.close_count, 1)

    def test_malformed_restore_acknowledgement_disconnects_with_protocol_error(self):
        valid = dict(restored=True, keep_wifi=False, boot_original=False, reboot_scheduled=True)
        cases = ({}, {**valid, 'restored': False}, {**valid, 'restored': 1},
                 {**valid, 'keep_wifi': True}, {**valid, 'keep_wifi': 0},
                 {**valid, 'boot_original': True}, {**valid, 'reboot_scheduled': False},
                 {**valid, 'reboot_scheduled': 1}, {**valid, 'extra': 'unknown'})
        for data in cases:
            with self.subTest(data=data):
                def invalid(request, result):
                    result['data'] = copy.deepcopy(data)
                    return result
                robot, wire = self.connect(RestoreTransport(restore_reply=invalid))
                before = len(wire.requests)
                with self.assertRaises(ProtocolError): robot.restore_defaults()
                self.assertTrue(wire.closed)
                self.assertEqual([r['op'] for r in wire.requests[before:]], ['device.restore_defaults'])

    def test_structured_device_rejection_keeps_connection_usable(self):
        def reject(request, result):
            return response(request, code='RECOVERY_INVALID', message='backup image missing')
        robot, wire = self.connect(RestoreTransport(restore_reply=reject))
        with self.assertRaises(DeviceError) as error: robot.restore_defaults(boot_original=True)
        self.assertEqual(error.exception.code, 'RECOVERY_INVALID')
        self.assertFalse(wire.closed)
        self.assertTrue(robot.get_status()['session_active'])
        self.assertEqual(sum(r['op'] == 'device.restore_defaults' for r in wire.requests), 1)

    def test_transport_failure_after_submission_disconnects_without_more_requests(self):
        def disconnected(request, result): raise OSError('rebooted before acknowledgement')
        robot, wire = self.connect(RestoreTransport(restore_reply=disconnected))
        before = len(wire.requests)
        with self.assertRaises(ConnectionLostError): robot.restore_defaults()
        self.assertTrue(wire.closed)
        self.assertEqual([r['op'] for r in wire.requests[before:]], ['device.restore_defaults'])

    def test_heartbeat_and_parallel_requests_cannot_follow_restore_ack(self):
        restoring, release, query_started = threading.Event(), threading.Event(), threading.Event()
        errors = []
        def delayed(request, result):
            restoring.set()
            if not release.wait(.5): raise RuntimeError('test release timed out')
            result['data'] = dict(restored=True, **request['args'], reboot_scheduled=True)
            return result
        robot, wire = self.connect(RestoreTransport(restore_reply=delayed), heartbeat_interval=.002)
        def restore():
            try: robot.restore_defaults()
            except BaseException as error: errors.append(error)
        def query():
            query_started.set()
            try: robot.get_status()
            except BaseException as error: errors.append(error)
        worker = threading.Thread(target=restore)
        worker.start()
        self.assertTrue(restoring.wait(.5))
        reader = threading.Thread(target=query)
        reader.start()
        self.assertTrue(query_started.wait(.5))
        release.set()
        worker.join(1)
        reader.join(1)
        self.assertFalse(worker.is_alive())
        self.assertFalse(reader.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ConnectionLostError)
        restore_index = next(i for i, r in enumerate(wire.requests) if r['op'] == 'device.restore_defaults')
        self.assertEqual(len(wire.requests), restore_index + 1)
        self.assertFalse(robot._thread.is_alive())
        self.assertEqual(wire.close_count, 1)

    def test_parallel_close_during_restore_closes_transport_once_without_close_rpc(self):
        restoring, release, closing = threading.Event(), threading.Event(), threading.Event()
        errors = []
        def delayed(request, result):
            restoring.set()
            if not release.wait(.5): raise RuntimeError('test release timed out')
            result['data'] = dict(restored=True, **request['args'], reboot_scheduled=True)
            return result
        robot, wire = self.connect(RestoreTransport(restore_reply=delayed))
        original_discard = robot.ai._discard_recording
        def observed_discard():
            closing.set()
            original_discard()
        def restore():
            try: robot.restore_defaults()
            except BaseException as error: errors.append(error)
        worker = threading.Thread(target=restore)
        worker.start()
        self.assertTrue(restoring.wait(.5))
        with patch.object(robot.ai, '_discard_recording', side_effect=observed_discard):
            closer = threading.Thread(target=robot.close)
            closer.start()
            self.assertTrue(closing.wait(.5))
            release.set()
            worker.join(1)
            closer.join(1)
        self.assertFalse(worker.is_alive())
        self.assertFalse(closer.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(wire.close_count, 1)
        self.assertEqual(wire.requests[-1]['op'], 'device.restore_defaults')


if __name__ == '__main__':
    unittest.main()
