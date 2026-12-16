"""SDMMC probes and bounded, create-only files in a test namespace."""

import base64
import re
import threading
import uuid
import zlib

from .errors import ProtocolError, UnsupportedCapability


_PIN_NAMES = ("clk", "cmd", "d0", "d1", "d2", "d3", "cd")
MAX_FILE_BYTES = 1048576
FILE_CHUNK_BYTES = 768
MAX_DIRECTORY_ENTRIES = 256
_RUN = re.compile(r"[0-9a-f]{16,32}")
_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def _directory(value):
    if (type(value) is not str or not value.startswith('/ai_maker_test/')
            or _RUN.fullmatch(value[len('/ai_maker_test/'):]) is None):
        raise ValueError('目录须为/ai_maker_test/加16～32位小写十六进制测试名')
    return value


def _path(value):
    if type(value) is not str or '/' not in value:
        raise ValueError('SD文件路径无效')
    directory, name = value.rsplit('/', 1)
    _directory(directory)
    if _FILE.fullmatch(name) is None or '..' in name:
        raise ValueError('文件名须以ASCII字母数字开头，1～64字符，仅含字母数字_.-且不得含..')
    return value


def _uint(value, maximum=MAX_FILE_BYTES):
    return type(value) is int and 0 <= value <= maximum


def _pins(values, builtin_pin=48):
    if not isinstance(values, dict) or set(values) != set(_PIN_NAMES):
        raise ValueError("pins须包含clk、cmd、d0、d1、d2、d3、cd")
    for name, pin in values.items():
        if name == "cd" and type(pin) is int and pin == -1:
            continue
        if (type(pin) is not int or not (1 <= pin <= 21 or 38 <= pin <= 48)
                or pin in (3, 19, 20, 43, 44, 45, 46, builtin_pin)):
            raise ValueError(f"{name}须为当前ESP32-S3板型可用的整数GPIO；cd可用-1禁用")
    assigned = [pin for pin in values.values() if pin != -1]
    if len(set(assigned)) != len(assigned):
        raise ValueError("SD信号GPIO不能重复")
    return values


def _frequency(value):
    if type(value) is not int or not 400 <= value <= 20000:
        raise ValueError("frequency_khz须为400～20000的整数")
    return value


class Sd:
    """Manage one SD session; file writes create new files and never overwrite."""

    def __init__(self, robot):
        self._robot = robot
        self._file_lock = threading.RLock()
        self._created_directories = set()

    def _builtin_pin(self):
        return self._robot._info.get("builtin_led", {}).get("pin", 48)

    def _status(self, value):
        try:
            for key in ("tested", "initialized", "read_ok", "cleanup_ok", "pins_claimed"):
                if type(value[key]) is not bool:
                    raise ValueError(key)
            if value["present"] is not None and type(value["present"]) is not bool:
                raise ValueError("present")
            if value["card_type"] not in ("none", "sd", "mmc", "unknown"):
                raise ValueError("card_type")
            for key, maximum in (("capacity_bytes", 2**64 - 1),
                                 ("sector_size", 2**32 - 1),
                                 ("sector0_crc32", 2**32 - 1)):
                if type(value[key]) is not int or not 0 <= value[key] <= maximum:
                    raise ValueError(key)
            if not isinstance(value["error"], str):
                raise ValueError("error")
            _frequency(value["frequency_khz"])
            width = value["bus_width"]
            if type(width) is int and width == 4:
                _pins(value["pins"], self._builtin_pin())
            elif (type(width) is not int or width != 1 or
                  self._robot._info.get("capabilities", {}).get("sd_onboard") is not True or
                  value["pins"] != dict(clk=39, cmd=38, d0=40, d1=-1, d2=-1, d3=-1, cd=-1) or
                  any(type(pin) is not int for pin in value["pins"].values()) or value["filesystem_mounted"]):
                raise ValueError("bus_width")
            if type(value["filesystem_mounted"]) is not bool or value["physical_verified"] is not False:
                raise ValueError("verification flags")
            if value["filesystem_mounted"] and (
                    self._robot._info.get('capabilities', {}).get('sd_files') is not True
                    or not value['pins_claimed'] or not value['initialized']):
                raise ValueError('mounted filesystem ownership')
            if value["read_ok"] and (not value["tested"] or not value["initialized"]
                                     or value["card_type"] == "none"
                                     or value["capacity_bytes"] == 0 or value["sector_size"] == 0):
                raise ValueError("read result")
        except (KeyError, TypeError, ValueError):
            raise ProtocolError("开发板SD只读探测回执格式无效") from None
        return value

    def _request(self, operation, args=None):
        if self._robot._info.get("capabilities", {}).get("sd_probe") is not True:
            raise UnsupportedCapability("当前固件不支持SD只读探测，需要sd_probe能力")
        return self._status(self._robot._request(f"sd.{operation}", args))

    def status(self):
        """Return the cached report; does not sample CD or touch GPIO."""
        return self._request("status")

    def probe_onboard(self):
        """Read sector zero from the fixed 1-bit CAM board slot without mounting."""
        if self._robot._info.get("capabilities", {}).get("sd_onboard") is not True:
            raise UnsupportedCapability("当前固件未声明 CAM 板载卡槽探测能力")
        result = self._request("onboard.probe")
        if result["bus_width"] != 1:
            raise ProtocolError("CAM 板载卡槽应返回一位 SDMMC 回执")
        return result

    def probe(self, *, clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5,
              frequency_khz=20000):
        """Probe once and read sector zero without mounting; never retries.

        Requires a control session and can take several seconds. Use Robot's
        timeout=15.0 with its default heartbeat. CD is active low; cd=-1 disables
        card detection. A missing card or read failure returns a report whose
        error explains the result. The probe attempts GPIO cleanup before reply.
        """
        pins = _pins(dict(clk=clk, cmd=cmd, d0=d0, d1=d1, d2=d2, d3=d3, cd=cd),
                     self._builtin_pin())
        return self._request("probe", dict(pins, frequency_khz=_frequency(frequency_khz)))

    def release(self):
        """Attempt to release GPIO left claimed after failed probe cleanup."""
        with self._file_lock:
            result = self._request("release")
            if result['cleanup_ok'] and not result['filesystem_mounted'] and not result['pins_claimed']:
                self._created_directories.clear()
            return result

    def _check_files(self):
        if self._robot._info.get('capabilities', {}).get('sd_files') is not True:
            raise UnsupportedCapability('当前固件不支持受限SD文件操作，需要sd_files能力')

    def _file_request(self, operation, args=None):
        self._check_files()
        return self._robot._request('sd.' + operation, args)

    def mount(self, *, clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5,
              frequency_khz=20000):
        """Mount FAT without formatting; retain GPIO until release/session close.

        A failed mount returns its diagnostic status. Mounting does not create
        test files. The fixed four-bit wiring is the same as probe().
        """
        self._check_files()
        pins = _pins(dict(clk=clk, cmd=cmd, d0=d0, d1=d1, d2=d2, d3=d3, cd=cd),
                     self._builtin_pin())
        with self._file_lock:
            result = self._status(self._file_request('mount', dict(
                pins, frequency_khz=_frequency(frequency_khz))))
            self._created_directories.clear()
            return result

    def create_test_directory(self, name=None):
        """Exclusively create /ai_maker_test/<hex>; existing names are refused."""
        self._check_files()
        if name is None: name = uuid.uuid4().hex
        if type(name) is not str or _RUN.fullmatch(name) is None:
            raise ValueError('测试目录名须为16～32位小写十六进制字符')
        path = '/ai_maker_test/' + name
        with self._file_lock:
            result = self._file_request('directory.create', {'name': name})
            if type(result) is not dict or result.get('path') != path:
                raise ProtocolError('SD新目录回执路径不匹配')
            self._created_directories.add(path)
            return result

    def write_bytes(self, path, data):
        """Create one new file, up to1MiB, in a directory created by this Sd.

        Chunks, offsets, size and CRC32 are checked. Errors stop transmission;
        an accepted upload is closed with abort when possible. Partial files
        remain for diagnosis. No request is resent, overwritten or deleted.
        """
        self._check_files()
        _path(path)
        if type(data) is not bytes or len(data) > MAX_FILE_BYTES:
            raise ValueError('data须为最多1048576字节的bytes；允许空文件')
        with self._file_lock:
            if path.rsplit('/', 1)[0] not in self._created_directories:
                raise ValueError('写入目录须由本次Sd.create_test_directory新建')
            size, crc = len(data), zlib.crc32(data)
            begun = False
            try:
                reply = self._file_request('file.begin', dict(path=path, bytes=size, crc32=crc))
                begun = True
                if (type(reply) is not dict or reply.get('path') != path
                        or not _uint(reply.get('bytes')) or reply['bytes'] != 0
                        or not _uint(reply.get('next_offset')) or reply['next_offset'] != 0
                        or not _uint(reply.get('size')) or reply['size'] != size):
                    raise ProtocolError('SD上传开始回执无效')
                for offset in range(0, size, FILE_CHUNK_BYTES):
                    chunk = data[offset:offset + FILE_CHUNK_BYTES]
                    reply = self._file_request('file.write', dict(
                        offset=offset, data=base64.b64encode(chunk).decode('ascii')))
                    if (type(reply) is not dict or reply.get('path') != path
                            or not _uint(reply.get('bytes')) or reply['bytes'] != len(chunk)
                            or not _uint(reply.get('next_offset')) or reply['next_offset'] != offset + len(chunk)
                            or not _uint(reply.get('size')) or reply['size'] != size):
                        raise ProtocolError('SD上传分块长度或偏移回执无效；停止且不重发')
                reply = self._file_request('file.commit')
                begun = False
                if (type(reply) is not dict or reply.get('path') != path
                        or not _uint(reply.get('bytes')) or reply['bytes'] != size
                        or not _uint(reply.get('size')) or reply['size'] != size
                        or not _uint(reply.get('crc32'), 2**32 - 1) or reply['crc32'] != crc):
                    raise ProtocolError('SD上传结束长度或CRC32回执无效；不会重传文件')
                return reply
            except BaseException:
                if begun:
                    try: self.abort_upload()
                    except Exception: pass
                raise

    def abort_upload(self):
        """Close the current upload, retaining any created partial file."""
        with self._file_lock:
            reply = self._file_request('file.abort')
            try:
                path = reply['path']
                if path != '': _path(path)
                if not _uint(reply['bytes']) or not _uint(reply['size']) or reply['bytes'] > reply['size']:
                    raise ValueError('length')
                if path == '' and (reply['bytes'] != 0 or reply['size'] != 0):
                    raise ValueError('idle upload')
            except (KeyError, TypeError, ValueError):
                raise ProtocolError('SD上传终止回执无效') from None
            return reply

    def write_text(self, path, text):
        """Create a UTF-8 file without a BOM; never changes newline characters."""
        if type(text) is not str: raise ValueError('text须为字符串')
        try: payload = text.encode('utf8')
        except UnicodeEncodeError:
            raise ValueError('text须为有效UTF-8文本') from None
        return self.write_bytes(path, payload)

    def read_bytes(self, path):
        """Read a bounded test-namespace file through checked768-byte chunks."""
        self._check_files()
        _path(path)
        with self._file_lock:
            payload, expected_size = bytearray(), None
            while True:
                offset = len(payload)
                reply = self._file_request('file.read', dict(path=path, offset=offset, bytes=FILE_CHUNK_BYTES))
                try:
                    if (reply['path'] != path or not _uint(reply['offset']) or reply['offset'] != offset
                            or not _uint(reply['size']) or offset > reply['size']
                            or not _uint(reply['bytes'], FILE_CHUNK_BYTES)
                            or type(reply['eof']) is not bool or type(reply['data']) is not str):
                        raise ValueError('read envelope')
                    if expected_size is None: expected_size = reply['size']
                    if reply['size'] != expected_size: raise ValueError('file size changed')
                    chunk = base64.b64decode(reply['data'], validate=True)
                    if (len(chunk) != reply['bytes'] or len(chunk) != min(FILE_CHUNK_BYTES, expected_size - offset)
                            or reply['eof'] != (offset + len(chunk) == expected_size)):
                        raise ValueError('read length/eof')
                except (KeyError, TypeError, ValueError):
                    raise ProtocolError('SD读取长度、偏移、base64或结束标记无效；停止且不重发') from None
                payload.extend(chunk)
                if reply['eof']: return bytes(payload)

    def read_text(self, path):
        """Read UTF-8 text strictly; invalid encoding raises UnicodeDecodeError."""
        return self.read_bytes(path).decode('utf8')

    def list_files(self, directory):
        """List at most256 test-directory entries in checked pages of eight."""
        self._check_files()
        _directory(directory)
        with self._file_lock:
            offset, entries, names = 0, [], set()
            for _ in range(MAX_DIRECTORY_ENTRIES // 8 + 1):
                reply = self._file_request('files.list', dict(path=directory, offset=offset, limit=8))
                try:
                    if (reply['path'] != directory or not _uint(reply['offset'], MAX_DIRECTORY_ENTRIES)
                            or reply['offset'] != offset or type(reply['entries']) is not list
                            or len(reply['entries']) > 8):
                        raise ValueError('list envelope')
                    for entry in reply['entries']:
                        if (type(entry) is not dict or type(entry['name']) is not str
                                or _FILE.fullmatch(entry['name']) is None or '..' in entry['name']
                                or entry['name'] in names or not _uint(entry['size'])
                                or type(entry['directory']) is not bool):
                            raise ValueError('entry')
                        names.add(entry['name'])
                    entries.extend(reply['entries'])
                    if len(entries) > MAX_DIRECTORY_ENTRIES: raise ValueError('directory limit')
                    next_offset = reply['next_offset']
                    if next_offset is None: return entries
                    if (not _uint(next_offset, MAX_DIRECTORY_ENTRIES) or not reply['entries']
                            or next_offset != offset + len(reply['entries'])):
                        raise ValueError('next offset')
                    offset = next_offset
                except (KeyError, TypeError, ValueError):
                    raise ProtocolError('SD目录分页或条目回执无效') from None
            raise ProtocolError('SD目录分页超出256条限制')
