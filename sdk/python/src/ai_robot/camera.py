"""Board-camera capture, Wi-Fi streaming, and standalone preview settings."""
from __future__ import annotations

import base64
import binascii
from collections.abc import Mapping
from contextlib import contextmanager
import http.client
import io
import ipaddress
import math
import re
from dataclasses import dataclass
from threading import Lock
from time import monotonic

from .errors import ConnectionLostError, ProtocolError, RobotError, UnsupportedCapability
from .perception import Frame

MAX_FRAME_BYTES = 160 * 1024
CHUNK_BYTES = 768
_DISPLAY_SPI_CLOCKS = (8_000_000, 12_000_000, 15_000_000)
_FORMATS = ("auto", "jpeg", "rgb565")
_BOARD_PROFILES = ("none", "n16r8-cam", "external")
_BOARD_SENSOR_MODELS = ("auto", "ov3660")
_REQUIRED_PINS = frozenset(("xclk", "pclk", "sda", "scl", "vsync", "href", *(f"d{i}" for i in range(8))))
_OPTIONAL_PINS = frozenset(("pwdn", "reset"))
_NEUTRAL_BALANCE = (1.0, 1.0, 1.0)
_SENSOR_MODELS = {
    0x26: "ov2640", 0x3660: "ov3660", 0x5640: "ov5640",
    0x77: "ov7725", 0x76: "ov7670", 0x1410: "nt99141",
    0x2145: "gc2145", 0x232A: "gc032a", 0x9B: "gc0308",
    0x30: "bf3005", 0x20A6: "bf20a6", 0xDA4A: "sc101iot",
    0x9A46: "sc030iot", 0x31: "sc031gs", 0x039E: "mega_ccm",
    0x0955: "hm1055", 0x0360: "hm0360",
}
_RAW_ONLY = frozenset(_SENSOR_MODELS.values()) - {"ov2640", "ov3660", "ov5640", "nt99141", "mega_ccm"}

# RGB565 stores red in the high byte, blue in the low byte, and green across both.
# The green contributions have no overlapping bits after 6-to-8-bit expansion.
_RGB565_RED = bytes((byte & 0xf8) | (byte >> 5) for byte in range(256))
_RGB565_BLUE = bytes(((byte & 31) << 3) | ((byte & 31) >> 2) for byte in range(256))
_RGB565_GREEN_HIGH = bytes(((byte & 7) << 5) | ((byte & 7) >> 1) for byte in range(256))
_RGB565_GREEN_LOW = bytes((byte & 0xe0) >> 3 for byte in range(256))


@dataclass(frozen=True)
class CameraSettings:
    model: str = "auto"
    format: str = "auto"
    byte_order: str = "auto"
    channel_order: str = "rgb"
    white_balance: tuple[float, float, float] = _NEUTRAL_BALANCE


@dataclass(frozen=True)
class CameraShot:
    frame: Frame
    pixel_format: str
    sensor_pid: int
    received_bytes: int

    @property
    def sensor_model(self) -> str | None:
        """Name reported by the ESP camera driver's PID table."""
        return _SENSOR_MODELS.get(self.sensor_pid)


def _number(reply, key, low, high):
    value = reply.get(key)
    if type(value) is not int or not low <= value <= high:
        raise ProtocolError(f"相机回执 {key} 无效")
    return value


def _board_pins(pins: Mapping[str, int]) -> dict[str, int]:
    if not isinstance(pins, Mapping):
        raise ValueError("pins 须为相机信号到 GPIO 的映射")
    assigned = dict(pins)
    if not _REQUIRED_PINS <= assigned.keys() <= (_REQUIRED_PINS | _OPTIONAL_PINS):
        raise ValueError("pins 须提供 xclk、pclk、sda、scl、vsync、href、d0～d7，可选 pwdn、reset")
    used = set()
    for signal, pin in assigned.items():
        low = -1 if signal in _OPTIONAL_PINS else 0
        if type(pin) is not int or not low <= pin <= 48:
            raise ValueError(f"{signal} 须为有效的 GPIO 整数")
        if pin >= 0:
            if pin in used:
                raise ValueError("相机信号 GPIO 不能重复")
            used.add(pin)
    return assigned


def _board_config(reply: dict) -> dict:
    try:
        profile = reply["profile"]
        pins = reply["pins"]
        if profile not in _BOARD_PROFILES or not isinstance(pins, dict):
            raise ValueError
        if profile == "none":
            if pins:
                raise ValueError
        else:
            pins = _board_pins(pins)
        if "error" in reply and not isinstance(reply["error"], str):
            raise ValueError
    except (KeyError, ValueError):
        raise ProtocolError("相机板型配置回执无效") from None
    result = {"profile": profile, "pins": pins}
    if "error" in reply:
        result["error"] = reply["error"]
    return result


def _sensor_config(reply: dict) -> dict:
    model = reply.get("model")
    if model not in _BOARD_SENSOR_MODELS:
        raise ProtocolError("相机型号预设回执无效")
    return {"model": model}


def _decode(meta, payload, width, height, pixel_format, settings):
    if pixel_format == "jpeg":
        from PIL import Image

        try:
            with Image.open(io.BytesIO(payload), formats=("JPEG",)) as image:
                if image.size != (width, height):
                    raise ProtocolError("JPEG 尺寸与相机回执不同")
                with image.convert("RGB") as rgb:
                    return rgb.tobytes()
        except (OSError, ValueError) as error:
            raise ProtocolError("相机 JPEG 解码失败") from error
    stride = _number(meta, "stride_bytes", width * 2, MAX_FRAME_BYTES)
    reported_order = meta.get("byte_order")
    if len(payload) != stride * height or reported_order not in ("big", "little"):
        raise ProtocolError("RGB565 行步幅或字节序无效")
    order = reported_order if settings.byte_order == "auto" else settings.byte_order
    row_bytes = width * 2
    if stride != row_bytes:
        payload = b"".join(payload[start:start + row_bytes] for start in range(0, len(payload), stride))
    high, low = payload[::2], payload[1::2]
    if order == "little":
        high, low = low, high
    red, blue = high.translate(_RGB565_RED), low.translate(_RGB565_BLUE)
    green_high = int.from_bytes(high.translate(_RGB565_GREEN_HIGH), "little")
    green_low = int.from_bytes(low.translate(_RGB565_GREEN_LOW), "little")
    pixel_count = width * height
    green = (green_high | green_low).to_bytes(pixel_count, "little")
    pixels = bytearray(pixel_count * 3)
    if settings.channel_order == "bgr":
        red, blue = blue, red
    pixels[0::3], pixels[1::3], pixels[2::3] = red, green, blue
    return bytes(pixels)


def _balance_rgb(pixels, width, height, gains):
    if gains == _NEUTRAL_BALANCE:
        return pixels
    from PIL import Image

    table = [min(255, round(value * gain)) for gain in gains for value in range(256)]
    with Image.frombytes("RGB", (width, height), pixels) as image:
        with image.point(table) as corrected:
            return corrected.tobytes()


def _white_balance(gains):
    if not isinstance(gains, (tuple, list)) or len(gains) != 3 or any(
        type(gain) not in (int, float) or not 0.25 <= gain <= 4 or not math.isfinite(gain)
        for gain in gains
    ):
        raise ValueError("white_balance 须为三个 0.25～4 的有限 RGB 增益")
    return tuple(gains)


def _requested_format(settings, format):
    requested = settings.format if format is None else format
    if settings.model in _RAW_ONLY:
        if requested == "jpeg":
            raise UnsupportedCapability(f"{settings.model} 不提供原生 JPEG，请选择 rgb565")
        if requested == "auto":
            return "rgb565"
    return requested


def _http_frame_metadata(response):
    fields = {"frame_id": "X-Camera-Frame", "width": "X-Camera-Width",
              "height": "X-Camera-Height", "bytes": "Content-Length",
              "crc32": "X-Camera-Crc32", "sensor_pid": "X-Camera-Sensor",
              "age_ms": "X-Camera-Age-Ms"}
    meta = {"pixel_format": response.getheader("X-Camera-Format"),
            "byte_order": response.getheader("X-Camera-Byte-Order")}
    if meta["pixel_format"] == "rgb565":
        fields["stride_bytes"] = "X-Camera-Stride"
    for key, name in fields.items():
        value = response.getheader(name, "")
        if re.fullmatch("[0-9]{1,10}", value) is None:
            raise ProtocolError(f"相机 Wi-Fi 回执 {name} 无效")
        meta[key] = int(value)
    return meta


def _display_host(host: str) -> str:
    if not isinstance(host, str):
        raise ValueError("host 须为相机板的 IPv4 地址")
    address = ipaddress.IPv4Address(host)
    if address.packed[0] in (0, 127) or address.packed[0] >= 224:
        raise ValueError("host 须为相机板的局域网单播 IPv4 地址")
    return str(address)


@dataclass(frozen=True)
class _FrameHeader:
    frame_id: int
    width: int
    height: int
    size: int
    crc: int
    sensor: int
    pixel_format: str

    @classmethod
    def parse(cls, reply, settings, requested):
        sensor = _number(reply, "sensor_pid", 0, 0xffff)
        detected = _SENSOR_MODELS.get(sensor)
        if settings.model != "auto" and settings.model != detected:
            raise ProtocolError(f"相机型号不匹配，期望 {settings.model}，检测到 {detected or hex(sensor)}")
        pixel_format = reply.get("pixel_format")
        if pixel_format not in ("jpeg", "rgb565") or requested not in ("auto", pixel_format):
            raise ProtocolError("相机帧格式与请求不同")
        return cls(_number(reply, "frame_id", 1, 0xffffffff),
                   _number(reply, "width", 1, 320), _number(reply, "height", 1, 240),
                   _number(reply, "bytes", 1, MAX_FRAME_BYTES),
                   _number(reply, "crc32", 0, 0xffffffff), sensor, pixel_format)

    def decode(self, meta, payload, settings, started, source):
        if len(payload) != self.size or binascii.crc32(payload) != self.crc:
            raise ProtocolError("相机帧长度或 CRC32 不一致")
        pixels = _decode(meta, payload, self.width, self.height, self.pixel_format, settings)
        pixels = _balance_rgb(pixels, self.width, self.height, settings.white_balance)
        frame = Frame(pixels, self.width, self.height, "rgb24", str(self.frame_id), source, started)
        return CameraShot(frame, self.pixel_format, self.sensor, self.size)


class _WifiStream:
    def __init__(self, reply, settings, requested, timeout):
        self._settings = settings
        self._requested = requested
        self._lock = Lock()
        self._closed = False
        token = reply.get("token")
        try:
            address = str(ipaddress.IPv4Address(reply.get("ip")))
        except ipaddress.AddressValueError as error:
            raise ProtocolError("相机 Wi-Fi 回执地址无效") from error
        if type(token) is not str or re.fullmatch("[0-9a-f]{32}", token) is None:
            raise ProtocolError("相机 Wi-Fi 回执凭据无效")
        self._authorized = {"Authorization": f"Bearer {token}"}
        self._http = http.client.HTTPConnection(address, _number(reply, "port", 1, 65535), timeout=timeout)

    def capture(self) -> CameraShot:
        """Pull the next frame over the existing Wi-Fi connection."""
        with self._lock:
            if self._closed:
                raise ConnectionLostError("相机 Wi-Fi 会话已关闭")
            started = monotonic()
            try:
                self._http.request("GET", "/frame", headers=self._authorized)
                with self._http.getresponse() as response:
                    if response.status != 200:
                        raise ProtocolError(f"相机 Wi-Fi 取图失败，HTTP {response.status}")
                    if response.chunked or response.getheader("Content-Type") != "application/octet-stream":
                        raise ProtocolError("相机 Wi-Fi 帧响应格式无效")
                    meta = _http_frame_metadata(response)
                    header = _FrameHeader.parse(meta, self._settings, self._requested)
                    age_ms = _number(meta, "age_ms", 0, 0xffffffff)
                    payload = response.read(header.size)
                captured_at = max(0.0, started - age_ms / 1000)
                return header.decode(meta, payload, self._settings, captured_at, "board-camera-wifi")
            except (OSError, http.client.HTTPException) as error:
                self._http.close()
                raise ConnectionLostError("相机 Wi-Fi 取图连接中断") from error
            except ProtocolError:
                self._http.close()
                raise

    def _close(self):
        with self._lock:
            self._closed = True
            self._http.close()


class Camera:
    def __init__(self, robot):
        self._robot = robot
        self._lock = Lock()
        self._settings = CameraSettings()
        self._stream_active = False

    def set(self, *, model: str = "auto", format: str = "auto",
            byte_order: str = "auto", channel_order: str = "rgb",
            white_balance: tuple[float, float, float] = _NEUTRAL_BALANCE) -> CameraSettings:
        """Set host defaults for this Robot. The sensor is verified at capture."""
        if not isinstance(model, str):
            raise ValueError("相机型号须为字符串")
        model = model.strip().lower()
        if model == "gc2640":
            model = "gc2145"  # RHYX M21-45 on the CAM board reports PID 0x2145.
        if model == "ov3360":
            raise ValueError("当前驱动表中没有 OV3360，请核对是否为 OV3660 或使用 auto 识别")
        if model != "auto" and model not in _SENSOR_MODELS.values():
            raise ValueError(f"当前 SDK 无相机型号 {model!r}，请核对型号或用 auto")
        if format not in _FORMATS:
            raise ValueError("相机 format 须为 auto、jpeg 或 rgb565")
        if byte_order not in ("auto", "big", "little") or channel_order not in ("rgb", "bgr"):
            raise ValueError("RGB565 字节序须为 auto/big/little，通道顺序须为 rgb/bgr")
        settings = CameraSettings(model, format, byte_order, channel_order, _white_balance(white_balance))
        with self._lock:
            self._settings = settings
        return settings

    def _require(self, capability, *, control: bool = True):
        if self._robot._info.get("capabilities", {}).get(capability) is not True:
            raise UnsupportedCapability(f"当前固件未声明 {capability} 能力")
        if control and self._robot._read_only:
            raise UnsupportedCapability("此相机操作需要 USB 控制会话")

    def board_config(self) -> dict:
        """Read the saved camera profile and GPIO mapping."""
        self._require("camera_config", control=False)
        return _board_config(self._robot._request("camera.config.get"))

    def configure_board(self, *, profile: str, pins: Mapping[str, int] | None = None) -> dict:
        """Save a camera profile in maintenance mode. Reconnect to refresh capabilities."""
        self._require("camera_config")
        if profile not in _BOARD_PROFILES:
            raise ValueError("profile 须为 none、n16r8-cam 或 external")
        args = {"profile": profile}
        if pins is not None:
            if profile != "external":
                raise ValueError("只有 external 板型接受自定义引脚")
            args["pins"] = _board_pins(pins)
        return _board_config(self._robot._request("camera.config.set", args))

    def sensor_config(self) -> dict:
        """Read this board's saved sensor preset, without opening a control session."""
        self._require("camera_sensor_config", control=False)
        return _sensor_config(self._robot._request("camera.sensor.get"))

    def configure_sensor(self, *, model: str) -> dict:
        """Save the expected sensor model in maintenance mode."""
        self._require("camera_sensor_config")
        if not isinstance(model, str) or model.strip().lower() not in _BOARD_SENSOR_MODELS:
            raise ValueError("板端型号预设须为 auto 或 ov3660")
        model = model.strip().lower()
        result = _sensor_config(self._robot._request("camera.sensor.set", {"model": model}))
        if result["model"] != model:
            raise ProtocolError("保存的相机型号预设与请求不同")
        return result

    def web_status(self) -> dict:
        """Read the activation setting and current standalone HTTP state."""
        self._require("camera_web", control=False)
        return self._robot._request("camera.web.status")

    def configure_web(self, *, enabled: bool) -> dict:
        """Persist whether standalone preview is enabled, defaulting to on at the factory."""
        self._require("camera_web")
        if type(enabled) is not bool:
            raise ValueError("enabled 须为布尔值")
        return self._robot._request("camera.web.set", {"enabled": enabled})

    def display_status(self) -> dict:
        """Read this receiver's saved CAM source and TFT frame counters."""
        self._require("camera_display", control=False)
        return self._robot._request("camera.display.status")

    def configure_display(self, *, host: str | None, format: str = "jpeg",
                          mirror_x: bool | None = None, spi_hz: int | None = None) -> dict:
        """Save a LAN camera source on this screen board. Pass None to disable it."""
        self._require("camera_display")
        if format not in ("jpeg", "rgb565"):
            raise ValueError("format 须为 jpeg 或 rgb565")
        args: dict[str, str | bool | int] = {"host": "" if host is None else _display_host(host), "format": format}
        if mirror_x is not None:
            if type(mirror_x) is not bool:
                raise ValueError("mirror_x 须为布尔值或 None")
            self._require("camera_display_mirror")
            args["mirror_x"] = mirror_x
        if spi_hz is not None:
            if type(spi_hz) is not int or spi_hz not in _DISPLAY_SPI_CLOCKS:
                raise ValueError("spi_hz 须为 8000000、12000000 或 15000000")
            self._require("camera_display_spi_clock")
            if spi_hz == 15_000_000:
                self._require("display_spi_15mhz")
            args["spi_hz"] = spi_hz
        return self._robot._request("camera.display.set", args)

    def begin_live_display(self, host: str) -> dict:
        """Temporarily show remote JPEG and reserve a footer in the current USB session."""
        self._require("camera_display_live")
        return self._robot._request("camera.display.live", {"host": _display_host(host)})

    def display_overlay(self, first: str, second: str = "") -> dict:
        """Update the two live display lines. Refresh within 1.5 seconds to keep them visible."""
        self._require("camera_display_live")
        for line in (first, second):
            if not isinstance(line, str) or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in line):
                raise ValueError("识别文字须为不含控制字符的单行文字")
            try:
                if len(line.encode("utf-8")) > 96:
                    raise ValueError("每行识别文字最多 96 个 UTF-8 字节")
            except UnicodeEncodeError as error:
                raise ValueError("识别文字须为有效的 UTF-8") from error
        return self._robot._request("camera.display.overlay", {"lines": [first, second]})

    @contextmanager
    def stream(self, *, timeout: float = 8.0):
        """Keep the camera initialized and move frames over local Wi-Fi."""
        self._require("camera_wifi")
        if type(timeout) not in (int, float) or not 0 < timeout <= 60:
            raise ValueError("相机 Wi-Fi timeout 须大于 0 且不超过 60 秒")
        with self._lock:
            if self._stream_active:
                raise ProtocolError("当前 Robot 已打开相机 Wi-Fi 会话")
            settings = self._settings
            requested = _requested_format(settings, None)
            self._stream_active = True
        stream = failure = None
        try:
            endpoint = self._robot._request("camera.wifi.start", {"format": requested})
            stream = _WifiStream(endpoint, settings, requested, timeout)
            yield stream
        except BaseException as error:
            failure = error
            raise
        finally:
            try:
                if stream is not None:
                    stream._close()
            finally:
                try:
                    if self._robot._request("camera.wifi.stop").get("stopped") is not True:
                        raise ProtocolError("相机 Wi-Fi 停止回执无效")
                except RobotError as error:
                    if failure is None:
                        raise
                    failure.add_note(f"相机 Wi-Fi 清理失败: {error}")
                finally:
                    with self._lock:
                        self._stream_active = False

    def capture(self, *, format: str | None = None) -> CameraShot:
        """Capture one frame over USB and return pixels with format metadata."""
        if format is not None and format not in _FORMATS:
            raise ValueError("相机 format 须为 auto、jpeg 或 rgb565")
        self._require("camera")
        with self._lock:
            if self._stream_active:
                raise ProtocolError("相机 Wi-Fi 会话运行中，请使用该会话取图")
            settings = self._settings
            requested = _requested_format(settings, format)
            started = monotonic()
            failure = None
            try:
                meta = self._robot._request("camera.capture", {"format": requested})
                header = _FrameHeader.parse(meta, settings, requested)
                payload = self._read(header.frame_id, header.size)
                return header.decode(meta, payload, settings, started, "board-camera")
            except BaseException as error:
                failure = error
                raise
            finally:
                try:
                    reply = self._robot._request("camera.release")
                    if reply.get("released") is not True:
                        raise ProtocolError("相机释放回执无效")
                except RobotError as error:
                    if failure is None:
                        raise
                    failure.add_note(f"相机清理失败: {error}")

    def _read(self, frame_id, size):
        payload = bytearray()
        while len(payload) < size:
            offset = len(payload)
            expected = min(CHUNK_BYTES, size - offset)
            reply = self._robot._request("camera.read", {"frame_id": frame_id, "offset": offset})
            _number(reply, "frame_id", frame_id, frame_id)
            _number(reply, "offset", offset, offset)
            _number(reply, "bytes", expected, expected)
            encoded = reply.get("data")
            if type(encoded) is not str or len(encoded) != (expected + 2) // 3 * 4:
                raise ProtocolError("相机分块长度无效")
            try:
                chunk = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as error:
                raise ProtocolError("相机分块 Base64 无效") from error
            if len(chunk) != expected:
                raise ProtocolError("相机分块解码长度无效")
            payload.extend(chunk)
        return payload
