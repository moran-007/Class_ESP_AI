"""Production C++ protocol plus SDK file transfers, with simulated SD hardware."""
import hashlib
import os
from pathlib import Path
import unittest

from ai_robot import DeviceError, Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE'), 'requires native SD file core')
class SdFilesNativeTests(unittest.TestCase):
    def connect(self):
        executable = Path(os.environ['AI_MAKER_NATIVE']).with_name('test_sd_files_core.exe')
        self.assertTrue(executable.is_file())
        wire = ProcessTransport(executable, '--stdio')
        self.addCleanup(wire.close)
        robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(robot.close)
        return robot

    def test_binary_unicode_empty_and_paginated_listing_roundtrip(self):
        robot = self.connect()
        status = robot.sd.mount()
        self.assertTrue(status['filesystem_mounted'] and status['pins_claimed'])
        directory = robot.sd.create_test_directory()['path']
        binary = bytes((n * 29 + n // 7) & 255 for n in range(1703))
        robot.sd.write_bytes(directory + '/pattern.bin', binary)
        restored = robot.sd.read_bytes(directory + '/pattern.bin')
        self.assertEqual(hashlib.sha256(restored).digest(), hashlib.sha256(binary).digest())
        text = 'SD图片、文字、音频\n中文读回检查\n'
        robot.sd.write_text(directory + '/notice.txt', text)
        self.assertEqual(robot.sd.read_text(directory + '/notice.txt'), text)
        robot.sd.write_bytes(directory + '/empty.bin', b'')
        self.assertEqual(robot.sd.read_bytes(directory + '/empty.bin'), b'')
        for n in range(7): robot.sd.write_bytes(directory + f'/item{n}.bin', bytes([n]))
        files = robot.sd.list_files(directory)
        self.assertEqual(len(files), 10)
        self.assertEqual({x['name'] for x in files}, {'pattern.bin', 'notice.txt', 'empty.bin', *(f'item{n}.bin' for n in range(7))})
        with self.assertRaises(DeviceError) as caught:
            robot.sd.write_bytes(directory + '/pattern.bin', b'overwrite')
        self.assertEqual(caught.exception.code, 'FILE_EXISTS')
        self.assertEqual(robot.sd.read_bytes(directory + '/pattern.bin'), binary)
        robot.sd.release()
        self.assertFalse(robot.sd.status()['filesystem_mounted'])
        self.assertTrue(all(not p['owner'] for p in robot.list_pins() if p['pin'] in (1, 8, 13, 2, 9, 12, 5)))

    def test_current_pcb_screen_and_sd_have_distinct_claims(self):
        robot = self.connect()
        robot.display.set(panel='st7789_240x320', sck=10, mosi=11, cs=14,
                                rst=7, dc=21, backlight=6, rotation=1,
                          invert=True, brightness=60)
        robot.display.begin()
        self.assertTrue(robot.sd.mount()['filesystem_mounted'])
        owners = {p['pin']: p['owner'] for p in robot.list_pins()}
        self.assertTrue(all(owners[p] == 'sd' for p in (1, 8, 13, 2, 9, 12, 5)))
        self.assertTrue(all(owners[p] == 'display' for p in (10, 11, 14, 7, 21, 6)))
        robot.display.text('SD图文测试', x=8, y=12)
        robot.sd.release()
        self.assertTrue(robot.get_status()['display']['active'])
        self.assertEqual(robot.config.get()['revision'], 0)


if __name__ == '__main__':
    unittest.main()
