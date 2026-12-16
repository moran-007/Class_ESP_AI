"""只读测量 CAM 的 JPEG 长连接，使用本机 SDK 和 Python 标准库。"""

import argparse
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
from struct import Struct
from time import monotonic
from zlib import crc32

from ai_robot import Robot, RobotError


_RECORD = Struct("!III")


def measure(host, seconds):
    with closing(HTTPConnection(host, 80, timeout=8)) as connection:
        started = monotonic()
        connection.request("GET", "/stream")
        with connection.getresponse() as response:
            if response.status != 200:
                message = response.read(160).decode("utf-8", errors="replace")
                raise ValueError(f"HTTP {response.status} {message}")
            if (not response.chunked or response.getheader("X-Camera-Stream") != "latest-v1"
                    or response.getheader("X-Camera-Format") != "jpeg"
                    or response.getheader("Content-Type") != "application/octet-stream"
                    or response.getheader("X-Camera-Width") != "320"
                    or response.getheader("X-Camera-Height") != "240"):
                raise ValueError("JPEG 长连接格式不符")

            count = skipped = previous = 0
            first = monotonic()
            end = first + seconds
            while monotonic() < end:
                record = response.read(_RECORD.size)
                if len(record) != _RECORD.size:
                    raise EOFError("相机视频流提前断开")
                length, crc, sequence = _RECORD.unpack(record)
                if not 4 <= length <= 160 * 1024 or sequence == 0:
                    raise ValueError("JPEG 帧头不符")
                data = response.read(length)
                if (len(data) != length or crc32(data) != crc
                        or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9")):
                    raise ValueError("JPEG 帧完整性校验失败")
                now = monotonic()
                if not count:
                    first = now
                    end = first + seconds
                if previous:
                    step = (sequence - previous) & 0xFFFFFFFF
                    if not 0 < step < 0x80000000:
                        raise ValueError("JPEG 序号无效")
                    skipped += step - 1 - int(sequence < previous)
                previous = sequence
                count += 1
            return count, skipped, first - started, (count - 1) / (now - first) if count > 1 else 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera-ip", type=IPv4Address, help="CAM 的局域网 IPv4 地址")
    source.add_argument("--port", help="用 CAM 的 USB 串口只读查询 IPv4 地址")
    parser.add_argument("--seconds", type=float, default=10, help="首帧之后的采样秒数")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 120:
        parser.error("--seconds 须在 1～120 之间")
    try:
        host = str(args.camera_ip) if args.camera_ip else None
        if host is None:
            with Robot(port=args.port, read_only=True, timeout=5) as cam:
                host = cam.web.status()["ip"]
        if not host:
            raise ValueError("CAM 尚未取得网页 IPv4 地址")
        count, skipped, first, fps = measure(host, args.seconds)
        print(f"{host} 收到 {count} 帧，序号跳过 {skipped} 帧，首帧 {first:.3f} 秒，{fps:.2f} 帧/秒")
        return 0
    except (RobotError, OSError, HTTPException, ValueError, EOFError) as error:
        print(f"取流测试失败，{error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
