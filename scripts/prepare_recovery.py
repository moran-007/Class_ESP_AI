"""Provision the fixed original-image recovery slot using local USB only.

Without --write this only checks local artifacts and prints the intended range.
The device partition table and factory boot metadata must match before writes.
All flash readbacks remain in the project's ignored private backups directory.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_BYTES = 1283712
ORIGINAL_SHA256 = "d46f1b3afba83ba333bce3f9d719dc2a86434a4797cb2928d45e59ed59355661"
RECOVERY_ADDRESS = 0x610000
SLOT_BYTES = 0x300000
EXPECTED = {
    "nvs": (1, 2, 0x9000, 0x6000),
    "phy_init": (1, 1, 0xf000, 0x1000),
    "factory": (0, 0, 0x10000, SLOT_BYTES),
    "ota_0": (0, 0x10, 0x310000, SLOT_BYTES),
    "ota_1": (0, 0x11, RECOVERY_ADDRESS, SLOT_BYTES),
    "otadata": (1, 0, 0x910000, 0x2000),
    "storage": (1, 0x83, 0x920000, 0x6e0000),
}


def validate_image(path: Path) -> bytes:
    image = path.read_bytes()
    if len(image) != ORIGINAL_BYTES or hashlib.sha256(image).hexdigest() != ORIGINAL_SHA256:
        raise ValueError("The recovery file is not the preserved original 0.8.0 image")
    return image


def validate_partitions(blob: bytes) -> None:
    if len(blob) < 0xc00:
        raise ValueError("Incomplete partition-table readback")
    found = {}
    checksum_seen = False
    for offset in range(0, 0xc00, 32):
        entry = blob[offset:offset+32]
        if entry == b'\xff' * 32:
            break
        magic = struct.unpack_from('<H', entry)[0]
        if magic == 0xebeb:
            if entry[2:16] != b'\xff' * 14 or entry[16:] != hashlib.md5(blob[:offset]).digest():
                raise ValueError("Partition-table MD5 does not match")
            checksum_seen = True
            break
        if magic != 0x50aa:
            raise ValueError("Invalid partition entry")
        _, kind, subtype, address, size, raw_name, flags = struct.unpack('<HBBII16sI', entry)
        name = raw_name.split(b'\0', 1)[0].decode('ascii')
        if name in found or flags:
            raise ValueError("Duplicate or encrypted partition is unsupported")
        found[name] = (kind, subtype, address, size)
    if found != EXPECTED or not checksum_seen:
        raise ValueError("Device does not use the verified 16 MiB teaching layout")


def provision(port: str, tool: Path, image_path: Path) -> Path:
    image = validate_image(image_path)
    if not tool.is_file():
        raise ValueError("Local ESP32 esptool executable is missing")
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder = ROOT / 'backups' / f'recovery_provision_{stamp}'
    folder.mkdir(parents=True)
    log = folder / 'esptool.log'
    staged = folder / 'verified-original.bin'
    staged.write_bytes(image)

    def run(*args: str) -> None:
        command = [str(tool), '--chip', 'esp32s3', '--port', port, '--baud', '460800', *args]
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        with log.open('ab') as stream:
            stream.write(result.stdout)
        if result.returncode:
            raise RuntimeError(f'USB operation failed; inspect private log: {log}')

    table = folder / 'partition-table.bin'
    run('read-flash', '0x8000', '0x1000', str(table))
    validate_partitions(table.read_bytes())
    metadata = folder / 'otadata-before.bin'
    run('read-flash', '0x910000', '0x2000', str(metadata))
    if metadata.read_bytes() != b'\xff' * 0x2000:
        raise ValueError("Boot selection is not empty; refuse until the running/selected slot is inspected")
    # An invalid factory app could make the bootloader fall back to ota_1 even
    # with empty metadata. Prove the known-good original is in factory first.
    run('verify-flash', '0x10000', str(staged))
    # Empty metadata plus a verified original factory image selects factory.
    # Preserve the whole destination before touching it; never erase a running app.
    previous = folder / 'recovery-slot-before.bin'
    run('read-flash', hex(RECOVERY_ADDRESS), hex(SLOT_BYTES), str(previous))
    if len(previous.read_bytes()) != SLOT_BYTES:
        raise ValueError("Incomplete recovery-slot backup")
    run('write-flash', hex(RECOVERY_ADDRESS), str(staged))
    after = folder / 'recovery-image-readback.bin'
    run('read-flash', hex(RECOVERY_ADDRESS), str(ORIGINAL_BYTES), str(after))
    if after.read_bytes() != image:
        raise RuntimeError("Recovery image readback differs; do not select it")
    table_after = folder / 'partition-table-after.bin'
    metadata_after = folder / 'otadata-after.bin'
    run('read-flash', '0x8000', '0x1000', str(table_after))
    run('read-flash', '0x910000', '0x2000', str(metadata_after))
    if table_after.read_bytes() != table.read_bytes() or metadata_after.read_bytes() != metadata.read_bytes():
        raise RuntimeError("Partition table or selected boot changed unexpectedly; inspect private readbacks")
    report = {'original_sha256': ORIGINAL_SHA256, 'image_bytes': ORIGINAL_BYTES,
              'recovery_address': hex(RECOVERY_ADDRESS), 'slot_bytes': SLOT_BYTES,
              'partition_table_unchanged': True,
              'selected_boot_unchanged': True, 'readback_verified': True,
              'port': port, 'user_data_erased': False}
    (folder / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return folder


def main() -> None:
    default_tool = Path(os.environ.get('LOCALAPPDATA', '')) / 'Arduino15/packages/esp32/tools/esptool_py/5.3.1/esptool.exe'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM5')
    parser.add_argument('--esptool', type=Path, default=default_tool)
    parser.add_argument('--image', type=Path, default=ROOT/'backups/teaching_0.8.0_before_page_program/ai_maker_s3.ino.bin')
    parser.add_argument('--write', action='store_true', help='Actually provision the recovery slot, after USB preflight and backup')
    args = parser.parse_args()
    validate_image(args.image)
    if not args.write:
        print(f'Local image verified. Recovery slot {hex(RECOVERY_ADDRESS)}, {ORIGINAL_BYTES} bytes. Use --write to provision.')
        return
    print('Recovery original written and readback verified. Private backup:', provision(args.port, args.esptool, args.image))


if __name__ == '__main__':
    main()
