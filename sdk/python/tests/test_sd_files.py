"""Bounded SD test-file contracts; no real card or serial port is accessed."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch
import zlib

from ai_robot import DeviceError, ProtocolError, Robot, UnsupportedCapability
from test_sdk import ScriptTransport, response
from test_sd import snapshot

RUN = "0123456789abcdef0123456789abcdef"
DIRECTORY = "/ai_maker_test/" + RUN


class FileWire(ScriptTransport):
    def __init__(self, *, capability=True, forge=None):
        self.mounted = False
        self.directories = set()
        self.files = {}
        self.upload = None
        self.capability = capability
        self.forge = forge
        super().__init__(mutate=self.handle)

    def handle(self, request, reply):
        op, args = request['op'], request['args']
        data = None
        if op == 'device.info':
            reply['data']['capabilities'].update(sd_probe=True, sd_files=self.capability)
        elif op in ('sd.mount', 'sd.status', 'sd.release'):
            if op == 'sd.mount': self.mounted = True
            elif op == 'sd.release': self.mounted = False
            data = snapshot(tested=True, present=True, initialized=True,
                            card_type='sd', capacity_bytes=2**35, sector_size=512,
                            pins_claimed=self.mounted, filesystem_mounted=self.mounted)
        elif op == 'sd.directory.create':
            path = '/ai_maker_test/' + args['name']
            if path in self.directories: return response(request, code='FILE_EXISTS')
            self.directories.add(path)
            data = {'path': path}
        elif op == 'sd.file.begin':
            if args['path'] in self.files: return response(request, code='FILE_EXISTS')
            self.upload = dict(path=args['path'], size=args['bytes'], crc32=args['crc32'], data=bytearray())
            self.files[args['path']] = b''
            data = dict(path=args['path'], bytes=0, next_offset=0, size=args['bytes'])
        elif op == 'sd.file.write':
            chunk = base64.b64decode(args['data'], validate=True)
            if args['offset'] != len(self.upload['data']): return response(request, code='OFFSET_MISMATCH')
            self.upload['data'].extend(chunk)
            self.files[self.upload['path']] = bytes(self.upload['data'])
            data = dict(path=self.upload['path'], bytes=len(chunk),
                        next_offset=len(self.upload['data']), size=self.upload['size'])
        elif op == 'sd.file.commit':
            upload, self.upload = self.upload, None
            payload = self.files[upload['path']]
            data = dict(path=upload['path'], bytes=len(payload), size=len(payload),
                        crc32=zlib.crc32(payload))
        elif op == 'sd.file.abort':
            upload, self.upload = self.upload, None
            data = dict(path=upload['path'] if upload else '',
                        bytes=len(upload['data']) if upload else 0,
                        size=upload['size'] if upload else 0)
        elif op == 'sd.file.read':
            payload = self.files[args['path']]
            chunk = payload[args['offset']:args['offset'] + args['bytes']]
            data = dict(path=args['path'], offset=args['offset'], bytes=len(chunk),
                        size=len(payload), data=base64.b64encode(chunk).decode(),
                        eof=args['offset'] + len(chunk) == len(payload))
        elif op == 'sd.files.list':
            entries = [dict(name=p.rsplit('/', 1)[1], size=len(v), directory=False)
                       for p, v in sorted(self.files.items()) if p.rsplit('/', 1)[0] == args['path']]
            chunk = entries[args['offset']:args['offset'] + args['limit']]
            next_offset = args['offset'] + len(chunk)
            data = dict(path=args['path'], offset=args['offset'], entries=chunk,
                        next_offset=next_offset if next_offset < len(entries) else None)
        if data is not None: reply = response(request, data)
        return self.forge(request, reply) if self.forge else reply


class SdFilesTests(unittest.TestCase):
    def connect(self, **options):
        readonly = options.pop('read_only', False)
        wire = FileWire(**options)
        robot = Robot(transport=wire, heartbeat_interval=None, read_only=readonly)
        self.addCleanup(robot.close)
        return robot.sd, wire

    def ready(self, **options):
        sd, wire = self.connect(**options)
        sd.mount()
        self.assertEqual(sd.create_test_directory(RUN), {'path': DIRECTORY})
        return sd, wire

    def test_mount_and_new_directory_enable_bounded_roundtrip(self):
        sd, wire = self.ready()
        payload = bytes((n * 37 + n // 256) % 256 for n in range(1573))
        path = DIRECTORY + '/sample.bin'
        result = sd.write_bytes(path, payload)
        self.assertEqual(result, dict(path=path, bytes=len(payload), size=len(payload), crc32=zlib.crc32(payload)))
        self.assertEqual(sd.read_bytes(path), payload)
        self.assertEqual([r['args']['offset'] for r in wire.requests if r['op'] == 'sd.file.write'], [0, 768, 1536])
        self.assertEqual(sd.list_files(DIRECTORY), [dict(name='sample.bin', size=len(payload), directory=False)])

    def test_mount_report_keeps_claim_and_release_clears_writable_scope(self):
        sd, wire = self.ready()
        status = sd.status()
        self.assertTrue(status['filesystem_mounted'] and status['pins_claimed'])
        mount = next(r for r in wire.requests if r['op'] == 'sd.mount')
        self.assertEqual(mount['args'], dict(clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5, frequency_khz=20000))
        self.assertFalse(sd.release()['filesystem_mounted'])
        with self.assertRaises(ValueError): sd.write_bytes(DIRECTORY + '/later.bin', b'x')

    def test_capability_gate_and_read_only_refuse_file_operations_before_io(self):
        for capability in (False, None, 1, 'true'):
            sd, wire = self.connect(capability=capability)
            before = len(wire.requests)
            for operation in (sd.mount, lambda: sd.create_test_directory(RUN),
                              lambda: sd.read_bytes(DIRECTORY + '/x'),
                              lambda: sd.list_files(DIRECTORY), sd.abort_upload):
                with self.assertRaises(UnsupportedCapability): operation()
            self.assertEqual(len(wire.requests), before)
        sd, wire = self.connect(read_only=True)
        before = len(wire.requests)
        for operation in (sd.mount, lambda: sd.create_test_directory(RUN),
                          lambda: sd.read_bytes(DIRECTORY + '/x'),
                          lambda: sd.list_files(DIRECTORY), sd.abort_upload):
            with self.assertRaises(UnsupportedCapability): operation()
        self.assertEqual(len(wire.requests), before)

    def test_unique_directory_name_validation_and_collision_do_not_retry(self):
        sd, wire = self.connect()
        before = len(wire.requests)
        for name in ('', 'f'*15, 'f'*33, 'F'*16, '../' + RUN, True, 123, '目录' * 8):
            with self.subTest(name=name), self.assertRaises(ValueError):
                sd.create_test_directory(name)
        self.assertEqual(len(wire.requests), before)
        created = sd.create_test_directory()['path']
        self.assertRegex(created, r'^/ai_maker_test/[0-9a-f]{32}$')
        before = len(wire.requests)
        with self.assertRaises(DeviceError) as error:
            sd.create_test_directory(created.rsplit('/', 1)[1])
        self.assertEqual(error.exception.code, 'FILE_EXISTS')
        self.assertEqual(len(wire.requests), before + 1)

    def test_invalid_path_data_and_uncreated_directory_never_start_upload(self):
        sd, wire = self.ready()
        invalid = ('/outside/file.txt', DIRECTORY, DIRECTORY + '/', DIRECTORY + '/..',
                   DIRECTORY + '/a..txt', DIRECTORY + '/dir/file', DIRECTORY + '/文件.txt',
                   DIRECTORY + '/_hidden', DIRECTORY + '/' + 'a'*65, DIRECTORY + '/a\\b',
                   DIRECTORY + '/a\0b')
        before = len(wire.requests)
        for path in invalid:
            with self.subTest(path=path), self.assertRaises(ValueError): sd.write_bytes(path, b'data')
            with self.subTest(read_path=path), self.assertRaises(ValueError): sd.read_bytes(path)
        for data in ('str', bytearray(b'data'), memoryview(b'data'), None, b'x' * (1048576 + 1)):
            with self.subTest(kind=type(data)), self.assertRaises(ValueError):
                sd.write_bytes(DIRECTORY + '/file', data)
        with self.assertRaises(ValueError): sd.write_bytes('/ai_maker_test/' + 'f'*32 + '/file', b'data')
        self.assertEqual(len(wire.requests), before)

    def test_empty_files_and_utf8_text_are_preserved_exactly(self):
        sd, wire = self.ready()
        self.assertEqual(sd.write_bytes(DIRECTORY + '/empty', b'')['crc32'], 0)
        self.assertEqual(sd.read_bytes(DIRECTORY + '/empty'), b'')
        text = '中文和 emoji🙂\n\r\n末行'
        sd.write_text(DIRECTORY + '/notice.txt', text)
        self.assertEqual(wire.files[DIRECTORY + '/notice.txt'], text.encode('utf8'))
        self.assertEqual(sd.read_text(DIRECTORY + '/notice.txt'), text)
        with self.assertRaises(ValueError): sd.write_text(DIRECTORY + '/bad.txt', '\ud800')
        with self.assertRaises(ValueError): sd.write_text(DIRECTORY + '/bad.txt', b'bytes')
        wire.files[DIRECTORY + '/bad.bin'] = b'\xff'
        with self.assertRaises(UnicodeDecodeError): sd.read_text(DIRECTORY + '/bad.bin')

    def test_existing_file_is_not_overwritten_and_begin_rejection_does_not_abort(self):
        sd, wire = self.ready()
        path = DIRECTORY + '/existing.bin'
        wire.files[path] = b'original'
        before = len(wire.requests)
        with self.assertRaises(DeviceError) as error: sd.write_bytes(path, b'replacement')
        self.assertEqual(error.exception.code, 'FILE_EXISTS')
        self.assertEqual(wire.files[path], b'original')
        self.assertEqual([r['op'] for r in wire.requests[before:]], ['sd.file.begin'])

    def test_bad_start_or_chunk_ack_stops_and_closes_without_retry_or_delete(self):
        cases = (('sd.file.begin', 'next_offset', True), ('sd.file.begin', 'size', False),
                 ('sd.file.write', 'bytes', 0), ('sd.file.write', 'next_offset', 767),
                 ('sd.file.write', 'size', 1000.0), ('sd.file.write', 'path', DIRECTORY + '/wrong'))
        for operation, key, value in cases:
            def forge(request, reply):
                if request['op'] == operation: reply['data'][key] = value
                return reply
            with self.subTest(operation=operation, key=key):
                sd, wire = self.ready(forge=forge)
                before = len(wire.requests)
                with self.assertRaises(ProtocolError): sd.write_bytes(DIRECTORY + '/partial.bin', b'x' * 1000)
                ops = [r['op'] for r in wire.requests[before:]]
                self.assertEqual(ops.count('sd.file.begin'), 1)
                self.assertLessEqual(ops.count('sd.file.write'), 1)
                self.assertEqual(ops.count('sd.file.abort'), 1)
                self.assertNotIn('sd.file.commit', ops)
                self.assertIn(DIRECTORY + '/partial.bin', wire.files)

    def test_bad_commit_crc_fails_without_retransmitting_file(self):
        def forge(request, reply):
            if request['op'] == 'sd.file.commit': reply['data']['crc32'] = True
            return reply
        sd, wire = self.ready(forge=forge)
        before = len(wire.requests)
        with self.assertRaises(ProtocolError): sd.write_bytes(DIRECTORY + '/complete.bin', b'complete')
        self.assertEqual([r['op'] for r in wire.requests[before:]],
                         ['sd.file.begin', 'sd.file.write', 'sd.file.commit'])
        self.assertEqual(wire.files[DIRECTORY + '/complete.bin'], b'complete')

    def test_forged_read_envelopes_are_rejected_after_one_read(self):
        updates = ({'path': DIRECTORY + '/other'}, {'offset': True}, {'offset': 1},
                   {'size': 1048577}, {'size': True}, {'bytes': 3}, {'eof': False},
                   {'eof': 1}, {'data': '%%%bad'}, {'data': 'eA=='}, {'data': None})
        for update in updates:
            def forge(request, reply):
                if request['op'] == 'sd.file.read': reply['data'].update(update)
                return reply
            with self.subTest(update=update):
                sd, wire = self.ready(forge=forge); wire.files[DIRECTORY + '/file'] = b'data'
                before = len(wire.requests)
                with self.assertRaises(ProtocolError): sd.read_bytes(DIRECTORY + '/file')
                self.assertEqual([r['op'] for r in wire.requests[before:]], ['sd.file.read'])

    def test_changing_read_size_and_short_nonterminal_chunks_stop(self):
        def forge(request, reply):
            if request['op'] == 'sd.file.read' and request['args']['offset']:
                reply['data']['size'] += 1
            return reply
        sd, wire = self.ready(forge=forge); wire.files[DIRECTORY + '/file'] = b'x' * 1000
        with self.assertRaises(ProtocolError): sd.read_bytes(DIRECTORY + '/file')
        self.assertEqual(sum(r['op'] == 'sd.file.read' for r in wire.requests), 2)

    def test_directory_pages_are_bounded_and_strict(self):
        sd, wire = self.ready()
        for n in range(19): wire.files[DIRECTORY + f'/f{n:02}'] = bytes(n)
        self.assertEqual(len(sd.list_files(DIRECTORY)), 19)
        self.assertEqual([r['args']['offset'] for r in wire.requests if r['op'] == 'sd.files.list'], [0, 8, 16])
        updates = ({'next_offset': 0}, {'next_offset': True}, {'next_offset': 257},
                   {'entries': [{'name': '..', 'size': 0, 'directory': False}]},
                   {'entries': [{'name': 'file', 'size': True, 'directory': False}]},
                   {'entries': [{'name': 'file', 'size': 0, 'directory': 0}]},
                   {'offset': True}, {'path': '/other'})
        for update in updates:
            def forge(request, reply):
                if request['op'] == 'sd.files.list': reply['data'].update(update)
                return reply
            with self.subTest(update=update):
                sd, wire = self.ready(forge=forge); wire.files[DIRECTORY + '/f'] = b''
                with self.assertRaises(ProtocolError): sd.list_files(DIRECTORY)
                self.assertEqual(sum(r['op'] == 'sd.files.list' for r in wire.requests), 1)

    def test_abort_idle_and_partial_file_are_not_deleted(self):
        sd, wire = self.ready()
        self.assertEqual(sd.abort_upload(), {'path': '', 'bytes': 0, 'size': 0})
        wire.upload = dict(path=DIRECTORY + '/partial', data=bytearray(b'x'), size=10)
        wire.files[DIRECTORY + '/partial'] = b'x'
        self.assertEqual(sd.abort_upload(), dict(path=DIRECTORY + '/partial', bytes=1, size=10))
        self.assertEqual(wire.files[DIRECTORY + '/partial'], b'x')


class MediaTests(unittest.TestCase):
    def test_deterministic_assets_have_real_bmp_utf8_and_pcm_wav_content(self):
        from ai_robot.sd_media import test_assets, decode_test_bmp, _wav_info
        assets = test_assets()
        self.assertEqual(assets, test_assets())
        self.assertIn('SD卡图文测试成功', assets['notice.txt'].decode('utf8'))
        width, height, rgb = decode_test_bmp(assets['test.bmp'])
        self.assertEqual((width, height, len(rgb)), (64, 48, 64 * 48 * 2))
        self.assertEqual(rgb[:2], b'\xf8\x00')
        audio = _wav_info(assets['tone.wav'])
        self.assertEqual((audio['samples'], audio['duration_seconds']), (6400, 0.4))
        self.assertFalse(audio['playback_performed'])

    def test_bmp_decoder_rejects_malformed_or_oversize_headers(self):
        from ai_robot.sd_media import test_assets, decode_test_bmp
        original = test_assets()['test.bmp']
        malformed = [b'', original[:-1], b'not bmp' + original[7:]]
        for offset, fmt, value in ((10, '<I', 50), (14, '<I', 124), (18, '<i', 321),
                                   (22, '<i', -48), (26, '<H', 2), (28, '<H', 32),
                                   (30, '<I', 1), (34, '<I', 10), (46, '<I', 1)):
            changed = bytearray(original); struct.pack_into(fmt, changed, offset, value); malformed.append(bytes(changed))
        for payload in malformed:
            with self.subTest(header=payload[:32]), self.assertRaises(ValueError): decode_test_bmp(payload)

    def fake_robot(self, *, corrupt=False, cleanup=False):
        from types import SimpleNamespace
        class Files:
            def __init__(self): self.files = {}; self.reads = {}; self.release_calls = 0
            def mount(self, **pins): return snapshot(tested=True, initialized=True, pins_claimed=True, filesystem_mounted=True)
            def create_test_directory(self): return {'path': DIRECTORY}
            def write_bytes(self, path, data): self.files[path] = data
            def read_bytes(self, path):
                data = bytes(bytearray(self.files[path])); self.reads[path] = data
                return data[:-1] if corrupt else data
            def list_files(self, directory): return [dict(name=p.rsplit('/', 1)[1], size=len(v), directory=False) for p, v in self.files.items()]
            def release(self):
                self.release_calls += 1
                return snapshot(cleanup_ok=not cleanup, pins_claimed=cleanup, filesystem_mounted=cleanup)
        class Display:
            def __init__(self): self.calls = []
            def set(self, **pins): self.calls.append(('set', pins))
            def begin(self): self.calls.append(('begin',))
            def fill(self, color): self.calls.append(('fill', color))
            def text(self, text, **options): self.calls.append(('text', text, options))
            def bitmap(self, x, y, width, height, pixels): self.calls.append(('bitmap', x, y, width, height, pixels))
            def release(self): self.calls.append(('release',)); return {'released': True}
        return SimpleNamespace(sd=Files(), display=Display(),
                               get_info=lambda: {'capabilities':dict(sd_files=True, display_bitmap=True, session_pin_claims=True)},
                               get_status=lambda: {'display':dict(width=320, height=240)}, wait=lambda seconds: None)

    def test_media_display_uses_downloaded_payload_and_keeps_wav_silent(self):
        from ai_robot.sd_media import run_media_test, decode_test_bmp
        robot = self.fake_robot()
        with patch('ai_robot.sd_media.decode_test_bmp', wraps=decode_test_bmp) as decoder:
            report = run_media_test(robot, hold_seconds=0)
        self.assertIs(decoder.call_args.args[0], robot.sd.reads[DIRECTORY + '/test.bmp'])
        self.assertTrue(report['passed'])
        self.assertFalse(report['physical_verified'] or report['audio_playback_performed'])
        self.assertEqual(len(report['files']), 3)
        calls = robot.display.calls
        bitmaps = [x for x in calls if x[0] == 'bitmap']
        self.assertEqual(len(bitmaps), 8)
        self.assertTrue(all(x[3] * x[4] <= 384 and len(x[5]) == x[3] * x[4] * 2 for x in bitmaps))
        self.assertTrue(any(x[0] == 'text' and 'SD卡' in x[1] for x in calls))
        self.assertEqual(calls[-1], ('release',))
        self.assertEqual(robot.sd.release_calls, 1)
        self.assertEqual(calls[0][1]['mosi'], 11)
        self.assertNotIn('unconfigure', [x[0] for x in calls])

    def test_corrupt_readback_prevents_display_and_cleanup_failure_is_not_pass(self):
        from ai_robot.sd_media import run_media_test
        robot = self.fake_robot(corrupt=True)
        with self.assertRaises(ProtocolError): run_media_test(robot, hold_seconds=0)
        self.assertEqual(robot.display.calls, [])
        self.assertEqual(robot.sd.release_calls, 1)
        robot = self.fake_robot(cleanup=True)
        with self.assertRaises(RuntimeError): run_media_test(robot, hold_seconds=0)

    def test_legacy_display_capability_is_rejected_before_sd_or_display_io(self):
        from ai_robot.sd_media import run_media_test
        robot = self.fake_robot()
        robot.get_info = lambda: {'capabilities':dict(sd_files=True, display_bitmap=True, session_pin_claims=False)}
        with self.assertRaises(UnsupportedCapability): run_media_test(robot)
        self.assertFalse(robot.sd.files or robot.display.calls)


class MediaScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = Path(__file__).resolve().parents[3] / 'tests/hardware/06_sd_media.py'
        spec = importlib.util.spec_from_file_location('sd_media_hardware_test', p)
        cls.script = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.script)

    def test_no_run_never_connects_and_missing_port_is_rejected(self):
        with patch.object(sys, 'argv', ['06_sd_media.py', '--port', 'COM12']), \
                patch.object(self.script, 'Robot') as robot, redirect_stdout(io.StringIO()):
            self.assertEqual(self.script.main(), 0); robot.assert_not_called()
        with patch.object(sys, 'argv', ['06_sd_media.py', '--run']), \
                patch.object(self.script, 'Robot') as robot, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit): self.script.main()
            robot.assert_not_called()

    def test_explicit_run_passes_current_pcb_pins_and_uses_result(self):
        with patch.object(sys, 'argv', ['06_sd_media.py', '--port', 'COM12', '--run']), \
                patch.object(self.script, 'Robot') as robot, \
                patch.object(self.script, 'run_media_test', return_value={'passed':True}) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(self.script.main(), 0)
            robot.assert_called_once_with(port='COM12', timeout=15.0)
            self.assertEqual(run.call_args.kwargs['sd_pins']['clk'], 1)
            self.assertEqual(run.call_args.kwargs['display_pins']['mosi'], 11)

    def test_script_errors_do_not_retry(self):
        with patch.object(sys, 'argv', ['06_sd_media.py', '--port', 'COM12', '--run']), \
                patch.object(self.script, 'Robot'), \
                patch.object(self.script, 'run_media_test', side_effect=RuntimeError('write failed')) as run, redirect_stderr(io.StringIO()):
            self.assertEqual(self.script.main(), 1); run.assert_called_once()


if __name__ == '__main__':
    unittest.main()
