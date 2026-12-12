"""Deterministic SD test assets and a USB/PC-mediated display demonstration.

This module has no import-time I/O and needs no Pillow. It does not provide
autonomous board-side image decoding or audio playback.
"""
import hashlib
import io
import math
import struct
import wave

from .errors import ProtocolError, UnsupportedCapability

SD_PINS = dict(clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5,
               frequency_khz=20000)
DISPLAY_PINS = dict(panel='st7789_240x320', sck=10, mosi=11, cs=14,
                    dc=21, rst=7, backlight=6, rotation=1, invert=True,
                    brightness=60)


def test_assets():
    """Return a64x48 BMP, Chinese UTF-8 TXT and0.4s quiet PCM WAV in memory."""
    width, height = 64, 48
    colors = ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0),
              (0, 255, 255), (255, 0, 255), (255, 255, 255), (64, 64, 64))
    pixels = bytearray()
    for y in reversed(range(height)):
        for x in range(width):
            red, green, blue = colors[x // 8]
            if y >= 24 and (x // 8 + y // 8) % 2:
                red, green, blue = red // 4, green // 4, blue // 4
            pixels.extend((blue, green, red))
    bmp = (struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
           + struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0,
                         len(pixels), 2835, 2835, 0, 0) + pixels)
    pcm = b''.join(struct.pack('<h', round(0.05 * 32767 * math.sin(2 * math.pi * 440 * n / 16000)))
                   for n in range(6400))
    wav = io.BytesIO()
    with wave.open(wav, 'wb') as clip:
        clip.setnchannels(1); clip.setsampwidth(2); clip.setframerate(16000)
        clip.writeframes(pcm)
    return {
        'test.bmp': bytes(bmp),
        'notice.txt': ('SD卡图文测试成功\n'
                       '本文件由SD卡完整读回后显示。\n'
                       '图片和音频同样进行SHA256读回核对。\n').encode('utf8'),
        'tone.wav': wav.getvalue(),
    }


def decode_test_bmp(payload):
    """Decode bounded24-bit, bottom-up BI_RGB BMP into RGB565 big-endian."""
    if type(payload) is not bytes or len(payload) < 54:
        raise ValueError('BMP须为至少54字节的bytes')
    magic, size, reserved1, reserved2, offset = struct.unpack_from('<2sIHHI', payload)
    dib, width, height, planes, bits, compression, image_bytes, _, _, colors, important = struct.unpack_from(
        '<IiiHHIIiiII', payload, 14)
    if (magic != b'BM' or size != len(payload) or reserved1 or reserved2
            or offset != 54 or dib != 40 or not 1 <= width <= 320
            or not 1 <= height <= 320 or planes != 1 or bits != 24
            or compression != 0 or colors != 0 or important != 0):
        raise ValueError('仅支持1～320像素、24bit无压缩、40字节DIB且不带调色板的正向BMP')
    stride = (width * 3 + 3) & ~3
    if image_bytes != stride * height or size != offset + image_bytes:
        raise ValueError('BMP像素长度或行填充无效')
    pixels = bytearray(width * height * 2)
    for y in range(height):
        row = offset + (height - y - 1) * stride
        for x in range(width):
            blue, green, red = payload[row + x * 3:row + x * 3 + 3]
            value = ((red >> 3) << 11) | ((green >> 2) << 5) | (blue >> 3)
            struct.pack_into('>H', pixels, (y * width + x) * 2, value)
    return width, height, bytes(pixels)


def _wav_info(payload):
    with wave.open(io.BytesIO(payload), 'rb') as clip:
        if (clip.getnchannels() != 1 or clip.getsampwidth() != 2
                or clip.getframerate() != 16000 or clip.getcomptype() != 'NONE'
                or not 1 <= clip.getnframes() <= 16000):
            raise ValueError('测试WAV须为不超过1秒的16000Hz单声道PCM16')
        frames = clip.readframes(clip.getnframes())
        if len(frames) != clip.getnframes() * 2:
            raise ValueError('测试WAV音频帧不完整')
        return dict(sample_rate=16000, channels=1, sample_width=2,
                    samples=clip.getnframes(), duration_seconds=clip.getnframes() / 16000,
                    playback_performed=False)


def run_media_test(robot, *, sd_pins=None, display_pins=None, hold_seconds=3):
    """Create/read back three SD assets, then draw the downloaded image/text.

    Data path: SD -> USB -> PC BMP/text decoder -> USB -> existing display API.
    WAV is stored and checked; only its metadata is displayed, with no sound.
    Only current-session display wiring is declared. No unconfigure, NVS edit,
    SD mode switch, pin-reuse experiment, existing-file replacement or deletion.
    """
    if (isinstance(hold_seconds, bool) or not isinstance(hold_seconds, (int, float))
            or not math.isfinite(hold_seconds) or not 0 <= hold_seconds <= 60):
        raise ValueError('hold_seconds须为0～60秒的有限数')
    capabilities = robot.get_info().get('capabilities', {})
    for name in ('sd_files', 'display_bitmap', 'session_pin_claims'):
        if capabilities.get(name) is not True:
            raise UnsupportedCapability('SD图文测试需要' + name + '能力')
    sd_pins = dict(SD_PINS if sd_pins is None else sd_pins)
    display_pins = dict(DISPLAY_PINS if display_pins is None else display_pins)
    report = dict(passed=False, physical_verified=False,
                  data_path='SD -> USB -> PC decode -> USB -> display',
                  audio_playback_performed=False, files=[])
    sd_owned = screen_owned = False
    primary_error = None
    directory = None
    try:
        mounted = robot.sd.mount(**sd_pins)
        sd_owned = mounted['pins_claimed'] or mounted['filesystem_mounted']
        report['mount'] = mounted
        if not mounted['filesystem_mounted'] or not mounted['cleanup_ok']:
            raise RuntimeError('SD挂载未通过：' + mounted['error'])
        directory = robot.sd.create_test_directory()['path']
        report['directory'] = directory
        downloaded = {}
        for name, payload in test_assets().items():
            path = directory + '/' + name
            robot.sd.write_bytes(path, payload)
            received = robot.sd.read_bytes(path)
            digest = hashlib.sha256(payload).hexdigest()
            if len(received) != len(payload) or hashlib.sha256(received).hexdigest() != digest:
                raise ProtocolError('SD文件完整读回SHA256不一致：' + name)
            downloaded[name] = received
            report['files'].append(dict(name=name, path=path, bytes=len(received),
                                        sha256=digest, readback_verified=True))
        listed = robot.sd.list_files(directory)
        if sorted((e['name'], e['size'], e['directory']) for e in listed) != sorted(
                (e['name'], e['bytes'], False) for e in report['files']):
            raise ProtocolError('SD新测试目录文件列表与完整读回文件不一致')
        report['listing'] = listed
        width, height, pixels = decode_test_bmp(downloaded['test.bmp'])
        notice = downloaded['notice.txt'].decode('utf8').splitlines()[0]
        audio = _wav_info(downloaded['tone.wav'])
        report['audio'] = dict(filename='tone.wav', **audio)
        robot.display.set(**display_pins)
        screen_owned = True
        robot.display.begin()
        state = robot.get_status().get('display', {})
        viewport_width, viewport_height = state.get('width'), state.get('height')
        if (type(viewport_width) is not int or type(viewport_height) is not int
                or not 128 <= viewport_width <= 320 or not 128 <= viewport_height <= 320):
            raise ProtocolError('图文测试需要至少128x128且不超过320x320的屏幕')
        robot.display.fill('black')
        robot.display.text('SD media readback', x=8, y=0, color='cyan')
        robot.display.text(notice, x=8, y=18, color='white')
        chunks = 0
        rows_per_chunk = 384 // width
        for y in range(0, height, rows_per_chunk):
            rows = min(rows_per_chunk, height - y)
            robot.display.bitmap(8, 40 + y, width, rows,
                                 pixels[y * width * 2:(y + rows) * width * 2])
            chunks += 1
        robot.display.text(f'tone.wav: {audio["duration_seconds"]:.1f}s', x=8, y=98, color='yellow')
        robot.display.text(f'{len(downloaded["tone.wav"])}B / no sound', x=8, y=114, color='white')
        if viewport_height >= 160:
            robot.display.text('SHA256 OK / PC relay', x=8, y=viewport_height - 20, color='green')
        report['display'] = dict(state='commanded', physical_verified=False,
                                 width=viewport_width, height=viewport_height,
                                 bitmap_chunks=chunks, image_from_sd=True, text_from_sd=True)
        robot.wait(hold_seconds)
    except BaseException as error:
        primary_error = error
        if directory is not None and hasattr(error, 'add_note'):
            error.add_note('本次SD测试目录保留：' + directory)
        raise
    finally:
        cleanup_errors = []
        if sd_owned:
            try:
                released = robot.sd.release()
                report['sd_release'] = released
                if (not released['cleanup_ok'] or released['filesystem_mounted'] or released['pins_claimed']):
                    raise RuntimeError('SD文件系统或GPIO未完整释放')
            except Exception as error:
                cleanup_errors.append(error)
        if screen_owned:
            try:
                released = robot.display.release()
                report['display_release'] = released
                if released.get('released') is not True:
                    raise ProtocolError('屏幕驱动释放回执无效')
            except Exception as error:
                cleanup_errors.append(error)
        if cleanup_errors:
            message = '；'.join(type(e).__name__ + ': ' + str(e) for e in cleanup_errors)
            if primary_error is not None:
                if hasattr(primary_error, 'add_note'): primary_error.add_note('清理仍需检查：' + message)
            else:
                raise RuntimeError('SD图文测试资源清理失败：' + message) from cleanup_errors[0]
    report['passed'] = True
    return report
