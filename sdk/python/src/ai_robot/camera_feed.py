"""Read the existing CAM dashboard frame endpoints without a USB session."""
from contextlib import closing, suppress
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
from math import isfinite
from socket import SHUT_RDWR
from struct import Struct
from threading import Condition, Event, Thread
from time import monotonic
from zlib import crc32

from .camera import (
    MAX_FRAME_BYTES, CameraSettings, _balance_rgb, _decode, _FrameHeader,
    _http_frame_metadata, _number, _white_balance,
)
from .errors import ConnectionLostError, ProtocolError, RobotError, UnsupportedCapability
from .perception import Frame

_LIVE_RECORD = Struct("!III")
_JPEG_BATCH = Struct("!II")
_JPEG_IDLE_SECONDS = 3.0
_RGB565_IDLE_SECONDS = 3.0
_RGB565_SIZES = {"160x120": (160, 120), "320x240": (320, 240)}


class _EndpointUnavailable(ProtocolError):
    pass


class _CameraConnection(HTTPConnection):
    _response_socket = None
    _interrupted = False

    def getresponse(self):
        # /stream sends Connection: close. HTTPConnection then detaches its
        # socket, but the response still owns the open socket file.
        self._response_socket = self.sock
        if self._interrupted:
            raise ConnectionLostError("CAM 取流已关闭")
        return super().getresponse()

    def limit_live_reads(self, seconds):
        self._response_socket.settimeout(min(self.timeout, seconds))

    def interrupt(self):
        self._interrupted = True
        socket = self.sock or self._response_socket
        if socket is not None:
            with suppress(OSError):
                socket.shutdown(SHUT_RDWR)


@dataclass(frozen=True)
class _Packet:
    sequence: int
    data: bytes
    captured_at: float
    pixel_format: str = "jpeg"
    width: int = 320
    height: int = 240
    stride: int = 0

    def decode(self, source, settings):
        meta = {"stride_bytes": self.stride, "byte_order": "big"}
        rgb = _decode(meta, self.data, self.width, self.height, self.pixel_format, settings)
        rgb = _balance_rgb(rgb, self.width, self.height, settings.white_balance)
        return Frame(rgb, self.width, self.height, "rgb24", str(self.sequence), source, self.captured_at)


def _check_response(response, path):
    if response.status == 200:
        return
    if response.status in (404, 405, 501):
        raise _EndpointUnavailable(f"CAM {path} 未提供（HTTP {response.status}）")
    detail = response.read(160).decode("ascii", errors="replace").strip()
    if (response.status == 400 and path.startswith("/stream?format=rgb565")
            and detail == "Unsupported preview option"):
        raise _EndpointUnavailable("旧固件只提供 RGB565 单帧")
    if response.status == 503 and detail == "CAMERA_FORMAT_UNSUPPORTED":
        raise UnsupportedCapability("CAM 镜头不支持原生 JPEG")
    raise ProtocolError(f"CAM {path} 返回 HTTP {response.status} {detail}".strip())


def _check_sequence(previous, sequence):
    step = (sequence - previous) & 0xffffffff
    if not sequence or (previous and not 0 < step < 0x80000000):
        raise ProtocolError("CAM 帧序号重复或倒退")


def _stream_packets(connection, *, live, rgb565_size=None):
    jpeg = rgb565_size is None
    pixel_format = "jpeg" if jpeg else "rgb565"
    width, height = (320, 240) if jpeg else _RGB565_SIZES[rgb565_size]
    path = ("/stream" if live else "/preview") if jpeg else f"/stream?format=rgb565&size={rgb565_size}"
    record = _LIVE_RECORD if live else _JPEG_BATCH
    stride = 0 if jpeg else width * 2
    sequence = 0
    while True:
        connection.request("GET", path)
        with connection.getresponse() as response:
            _check_response(response, path)
            if (not response.chunked or response.getheader("Content-Type") != "application/octet-stream"
                    or response.getheader("X-Camera-Format") != pixel_format
                    or response.getheader("X-Camera-Width") != str(width)
                    or response.getheader("X-Camera-Height") != str(height)
                    or (not jpeg and (response.getheader("X-Camera-Stride") != str(stride)
                                      or response.getheader("X-Camera-Byte-Order") != "big"))
                    or (live and response.getheader("X-Camera-Stream") != "latest-v1")):
                raise ProtocolError(f"CAM {pixel_format} 预览响应格式有误")
            if live:
                # Windows can leave a socket read pending after another
                # thread shuts it down. Bound that wait on an open stream.
                connection.limit_live_reads(_JPEG_IDLE_SECONDS if jpeg else _RGB565_IDLE_SECONDS)
            count = 0
            while header := response.read(record.size):
                if len(header) != record.size or (not live and count == 6):
                    raise ProtocolError("CAM 预览记录不完整或超限")
                length, checksum, *frame_number = record.unpack(header)
                number = frame_number[0] if live else (sequence % 0xffffffff) + 1
                _check_sequence(sequence, number)
                if not 4 <= length <= MAX_FRAME_BYTES or (not jpeg and length != stride * height):
                    raise ProtocolError("CAM 流帧长度无效")
                data = response.read(length)
                if (len(data) != length or crc32(data) != checksum
                        or (jpeg and (not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9")))):
                    raise ProtocolError("CAM 流帧长度、边界或 CRC32 校验失败")
                sequence, count = number, count + 1
                yield _Packet(sequence, data, monotonic(), pixel_format, width, height, stride)
            if live or not count:
                raise ConnectionLostError("CAM 预览流已中断")


def _single_packets(connection, settings, pixel_format, rgb565_size="160x120"):
    path = "/frame?format=jpeg" if pixel_format == "jpeg" else "/frame"
    if pixel_format == "rgb565" and rgb565_size == "320x240":
        path = "/frame?size=320x240"
    width, height = (320, 240) if pixel_format == "jpeg" else _RGB565_SIZES[rgb565_size]
    sequence = 0
    while True:
        connection.request("GET", path)
        with connection.getresponse() as response:
            _check_response(response, path)
            if pixel_format == "jpeg" and response.getheader("X-Camera-Format") == "rgb565":
                raise UnsupportedCapability("CAM 固件只提供 RGB565 单帧")
            mime = "image/jpeg" if pixel_format == "jpeg" else "application/octet-stream"
            if response.chunked or response.getheader("Content-Type") != mime:
                raise ProtocolError("CAM 单帧响应格式有误")
            meta = _http_frame_metadata(response)
            head = _FrameHeader.parse(meta, settings, pixel_format)
            stride = meta.get("stride_bytes", 0)
            if (head.width, head.height) != (width, height) or (
                pixel_format == "rgb565" and (
                    stride != width * 2 or head.size != stride * height or meta["byte_order"] != "big"
                )
            ):
                raise ProtocolError("CAM 单帧尺寸、行距或字节序有误")
            _check_sequence(sequence, head.frame_id)
            captured_at = max(0.0, monotonic() - _number(meta, "age_ms", 0, 0xffffffff) / 1000)
            data = response.read(head.size)
            if len(data) != head.size or crc32(data) != head.crc:
                raise ProtocolError("CAM 单帧长度或 CRC32 校验失败")
        sequence = head.frame_id
        yield _Packet(sequence, data, captured_at, pixel_format, width, height, stride)


def _packets(connection, settings, rgb565_size):
    if settings.format != "rgb565":
        try:
            for live in (True, False):
                try:
                    yield from _stream_packets(connection, live=live)
                except _EndpointUnavailable:
                    connection.close()
            yield from _single_packets(connection, settings, "jpeg")
        except (_EndpointUnavailable, UnsupportedCapability):
            if settings.format == "jpeg":
                raise
            connection.close()
    try:
        yield from _stream_packets(connection, live=True, rgb565_size=rgb565_size)
    except _EndpointUnavailable:
        connection.close()
        yield from _single_packets(connection, settings, "rgb565", rgb565_size)


class BoardCameraFeed:
    """One LAN camera and one consumer. Decode only the newest pending frame."""

    def __init__(self, host, *, format="auto", timeout=6.0, white_balance=(1, 1, 1),
                 rgb565_size="160x120"):
        address = IPv4Address(host)
        if address.is_unspecified or address.is_multicast or int(address) == 0xffffffff:
            raise ValueError("CAM 须使用单播 IPv4 地址")
        if format not in ("auto", "jpeg", "rgb565"):
            raise ValueError("CAM format 须为 auto、jpeg 或 rgb565")
        if type(timeout) not in (int, float) or not isfinite(timeout) or timeout <= 0:
            raise ValueError("CAM timeout 须为正的有限秒数")
        if rgb565_size not in ("160x120", "320x240"):
            raise ValueError("rgb565_size 须为 160x120 或 320x240")
        self.source = f"board-camera:{address}"
        self._settings = CameraSettings(format=format, white_balance=_white_balance(white_balance))
        self._rgb565_size = rgb565_size
        self._http = _CameraConnection(str(address), 80, timeout=timeout)
        self._changed = Condition()
        self._stop = Event()
        self._worker = None
        self._pending = None
        self._error = None

    def __enter__(self):
        if self._worker is not None or self._stop.is_set():
            raise RuntimeError("请为新的取流会话创建 BoardCameraFeed")
        self._worker = Thread(target=self._capture, name="ai-robot-camera-feed", daemon=True)
        self._worker.start()
        return self

    def _capture(self):
        while not self._stop.is_set():
            try:
                with closing(_packets(self._http, self._settings, self._rgb565_size)) as packets:
                    for packet in packets:
                        with self._changed:
                            if self._stop.is_set():
                                return
                            self._pending = packet
                            self._changed.notify()
            except (RobotError, HTTPException, OSError) as error:
                # Leave a failure for the consumer even if a new connection has already recovered.
                with self._changed:
                    if self._stop.is_set():
                        return
                    self._pending = None
                    self._error = str(error)
                    self._changed.notify()
            finally:
                self._http.close()
            self._stop.wait(0.5)

    def _read_packet(self, timeout):
        if type(timeout) not in (int, float) or not isfinite(timeout) or timeout < 0:
            raise ValueError("read timeout 须为非负的有限秒数")
        with self._changed:
            if self._worker is None or self._stop.is_set():
                raise RuntimeError("板载 CAM 取流须在 BoardCameraFeed 上下文内调用")
            self._changed.wait_for(
                lambda: self._pending is not None or self._error is not None or self._stop.is_set(),
                timeout=timeout,
            )
            if self._stop.is_set():
                return None
            if self._error is not None:
                error, self._error = self._error, None
                raise ConnectionLostError(error)
            packet, self._pending = self._pending, None
            return packet

    def read(self, *, timeout=0.25) -> Frame | None:
        """Return a distinct latest frame, None on timeout, or raise on a link failure."""
        packet = self._read_packet(timeout)
        return packet.decode(self.source, self._settings) if packet is not None else None

    def read_jpeg(self, *, timeout=0.25) -> bytes | None:
        """Read a checked 320×240 JPEG for forwarding without decoding it."""
        if self._settings.format != "jpeg":
            raise ValueError("read_jpeg 须以 format='jpeg' 创建 BoardCameraFeed")
        packet = self._read_packet(timeout)
        return packet.data if packet is not None else None

    def close(self):
        self._stop.set()
        with self._changed:
            self._pending = self._error = None
            self._changed.notify_all()
        self._http.interrupt()
        if self._worker is not None:
            idle = _JPEG_IDLE_SECONDS if self._settings.format == "jpeg" else _RGB565_IDLE_SECONDS
            self._worker.join(timeout=idle + 0.25)

    def __exit__(self, *_):
        self.close()
