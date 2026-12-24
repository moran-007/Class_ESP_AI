"""Read one frame from the existing N16R8 CAM dashboard on the local network."""
from http.client import HTTPException, HTTPResponse, RemoteDisconnected
from io import BufferedReader, BytesIO, RawIOBase
from ipaddress import IPv4Address, IPv4Network
import re
import socket
from time import monotonic
from zlib import crc32

from .errors import ConnectionLostError, ProtocolError, RequestTimeout
from .perception import Frame

_SIZE = (320, 240)
_MAX_FRAME_BYTES = 160 * 1024
_MAX_RESPONSE_BYTES = _MAX_FRAME_BYTES + 16 * 1024
_LAN_NETWORKS = tuple(IPv4Network(block) for block in (
    "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.168.0.0/16",
))


def _remaining(deadline):
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError("CAM network deadline expired")
    return seconds


class _DeadlineReader(RawIOBase):
    """Supply HTTPResponse with buffered I/O under one network deadline."""

    def __init__(self, connection, deadline):
        super().__init__()
        self._connection = connection
        self._deadline = deadline
        self._remaining_bytes = _MAX_RESPONSE_BYTES

    def readable(self):
        return True

    def makefile(self, mode):
        # HTTPResponse owns the reader. The caller still owns the socket.
        return BufferedReader(self)

    def readinto(self, buffer):
        if not self._remaining_bytes:
            raise ProtocolError("CAM 响应超过读取上限")
        self._connection.settimeout(_remaining(self._deadline))
        size = self._connection.recv_into(buffer, min(len(buffer), self._remaining_bytes))
        self._remaining_bytes -= size
        return size


def _single_header(response, name):
    values = response.headers.get_all(name, [])
    if len(values) != 1:
        raise ProtocolError(f"CAM 回执缺少唯一的 {name}")
    return values[0]


def _integer_header(response, name, minimum, maximum):
    value = _single_header(response, name)
    if re.fullmatch(r"[0-9]{1,10}", value) is None or not minimum <= int(value) <= maximum:
        raise ProtocolError(f"CAM 回执 {name} 不在合法范围")
    return int(value)


def read_camera_frame(host: str, *, port: int = 80, timeout: float = 6.0) -> Frame:
    """Read and validate one 320×240 JPEG, returning a decoded RGB Frame."""
    if not isinstance(host, str):
        raise ValueError("host 须为 CAM 的局域网 IPv4 字面地址")
    address = IPv4Address(host)
    if not any(address in net for net in _LAN_NETWORKS):
        raise ValueError("host 须为 CAM 的局域网 IPv4 字面地址")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("port 须为 1～65535 的整数")
    if type(timeout) not in (int, float) or not 0 < timeout <= 30:
        raise ValueError("timeout 须为 0～30 秒范围内的正数")

    from PIL import Image

    authority = str(address) if port == 80 else f"{address}:{port}"
    request = (f"GET /frame?format=jpeg HTTP/1.1\r\nHost: {authority}\r\n"
               "Accept: image/jpeg\r\nConnection: close\r\n\r\n").encode("ascii")
    requested_at = monotonic()
    deadline = requested_at + timeout
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            connection.settimeout(_remaining(deadline))
            connection.connect((str(address), port))
            connection.settimeout(_remaining(deadline))
            connection.sendall(request)
            with HTTPResponse(_DeadlineReader(connection, deadline), method="GET") as response:
                response.begin()
                if response.status != 200:
                    raise ProtocolError(f"CAM 单帧回执 HTTP {response.status}")
                if (response.getheader("Transfer-Encoding") is not None
                        or response.getheader("Content-Encoding") not in (None, "identity")
                        or _single_header(response, "Content-Type") != "image/jpeg"
                        or _single_header(response, "X-Camera-Format") != "jpeg"):
                    raise ProtocolError("CAM 回执须为带长度头的 JPEG 单帧")
                width = _integer_header(response, "X-Camera-Width", _SIZE[0], _SIZE[0])
                height = _integer_header(response, "X-Camera-Height", _SIZE[1], _SIZE[1])
                length = _integer_header(response, "Content-Length", 4, _MAX_FRAME_BYTES)
                frame_id = _integer_header(response, "X-Camera-Frame", 1, 0xffffffff)
                _integer_header(response, "X-Camera-Sensor", 0, 0xffff)
                checksum = _integer_header(response, "X-Camera-Crc32", 0, 0xffffffff)
                age = _integer_header(response, "X-Camera-Age-Ms", 0, 0xffffffff)
                # Include the whole request in the host-side freshness budget.
                captured_at = requested_at - age / 1000
                if captured_at < 0:
                    raise ProtocolError("CAM 回执帧龄超出主机可表示的时间范围")
                payload = response.read(length)
    except TimeoutError as error:
        raise RequestTimeout("CAM 单帧读取超时") from error
    except (RemoteDisconnected, OSError) as error:
        raise ConnectionLostError("CAM 连接或接收失败") from error
    except HTTPException as error:
        raise ProtocolError("CAM HTTP 回执无效") from error

    if (len(payload) != length or crc32(payload) != checksum
            or not payload.startswith(b"\xff\xd8") or not payload.endswith(b"\xff\xd9")):
        raise ProtocolError("CAM JPEG 长度、CRC32 或边界校验失败")
    try:
        with BytesIO(payload) as encoded, Image.open(encoded, formats=("JPEG",)) as image:
            if image.size != (width, height):
                raise ProtocolError("CAM JPEG 像素尺寸与回执不一致")
            with image.convert("RGB") as rgb:
                pixels = rgb.tobytes()
    except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ProtocolError("CAM JPEG 解码失败") from error

    return Frame(pixels, width, height, "rgb24", str(frame_id), f"board-camera:{address}:{port}", captured_at)
