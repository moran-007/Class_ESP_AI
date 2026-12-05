"""Offline validation for the fixed USB recovery provisioning tool."""
import hashlib
import importlib.util
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / 'scripts' / 'prepare_recovery.py'
spec = importlib.util.spec_from_file_location('prepare_recovery_test', SOURCE)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


def table(entries=None):
    raw = bytearray()
    for name, (kind, subtype, address, size) in (entries or recovery.EXPECTED).items():
        raw.extend(struct.pack('<HBBII16sI', 0x50aa, kind, subtype,
                               address, size, name.encode(), 0))
    raw.extend(b'\xeb\xeb' + b'\xff' * 14 + hashlib.md5(raw).digest())
    return bytes(raw).ljust(4096, b'\xff')


class RecoveryLayoutTests(unittest.TestCase):
    def test_only_exact_teaching_layout_and_valid_md5_are_accepted(self):
        recovery.validate_partitions(table())
        variants = []
        wrong = dict(recovery.EXPECTED)
        wrong['ota_1'] = (0, 0x11, 0x310000, recovery.SLOT_BYTES)
        variants.append(table(wrong))
        wrong = dict(recovery.EXPECTED)
        wrong['nvs'] = (1, 2, 0x9000, 0x5000)
        variants.append(table(wrong))
        damaged = bytearray(table()); damaged[10] ^= 1
        variants.extend([bytes(damaged), table()[:100], b'\xff'*4096])
        for source in variants:
            with self.subTest(source=source[:12]):
                with self.assertRaises(ValueError): recovery.validate_partitions(source)

    def test_original_image_requires_both_fixed_size_and_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder)/'bad.bin'; image.write_bytes(b'wrong')
            with self.assertRaises(ValueError): recovery.validate_image(image)
            with patch.object(recovery, 'ORIGINAL_BYTES', 5):
                with self.assertRaises(ValueError): recovery.validate_image(image)

    def provision_fake(self, folder, *, selected=False, bad_readback=False):
        root = Path(folder)
        tool = root/'esptool.exe'; tool.write_bytes(b'fake')
        image = root/'original.bin'; image.write_bytes(b'original-fixture')
        data = image.read_bytes(); calls = []
        metadata = (b'\0' if selected else b'\xff')*8192

        def execute(command, **kwargs):
            calls.append(command)
            operation, address = command[7:9]
            if operation == 'read-flash':
                size, destination = int(command[9], 0), Path(command[10])
                if address == '0x8000': content = table()
                elif address == '0x910000': content = metadata
                elif size == recovery.SLOT_BYTES: content = b'\xff'*size
                else: content = b'bad' if bad_readback else data
                destination.write_bytes(content)
            return subprocess.CompletedProcess(command, 0, b'fixture-only\n')

        with patch.object(recovery, 'ROOT', root), patch.object(recovery, 'ORIGINAL_BYTES', len(data)), \
                patch.object(recovery, 'ORIGINAL_SHA256', hashlib.sha256(data).hexdigest()), \
                patch.object(recovery.subprocess, 'run', side_effect=execute):
            result = recovery.provision('COM_TEST', tool, image)
        return result, calls

    def test_provision_backs_up_then_writes_only_fixed_recovery_slot(self):
        with tempfile.TemporaryDirectory() as folder:
            result, calls = self.provision_fake(folder)
            writes = [command for command in calls if command[7] == 'write-flash']
            self.assertEqual(len(writes), 1)
            self.assertEqual(writes[0][8], '0x610000')
            self.assertTrue((result/'recovery-slot-before.bin').is_file())
            self.assertTrue((result/'verified-original.bin').is_file())
            self.assertEqual([command[7] for command in calls],
                             ['read-flash']*2 + ['verify-flash','read-flash','write-flash'] + ['read-flash']*3)

    def test_nonfactory_boot_metadata_is_refused_before_any_write(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError): self.provision_fake(folder, selected=True)

    def test_wrong_readback_is_never_reported_as_success(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError): self.provision_fake(folder, bad_readback=True)


if __name__ == '__main__':
    unittest.main()
