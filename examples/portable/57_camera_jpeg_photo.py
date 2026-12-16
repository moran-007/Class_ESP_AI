"""从 CAM 板按所选尺寸拍照，校验并保存原生 JPEG。"""

import argparse
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from io import BytesIO
from ipaddress import IPv4Address
from pathlib import Path
import sys
from zlib import crc32

from ai_robot import Robot, RobotError
from PIL import Image


SIZES = ("320x240", "640x480", "800x600", "1024x768", "1600x1200", "2048x1536")


def camera_address(port):
    with Robot(port=port, read_only=True, timeout=8) as robot:
        web = robot.web.status()
        if not web["active"] or not web["ip"]:
            raise RuntimeError("板载网页还未上线，请先配网")
        return str(IPv4Address(web["ip"]))


def capture(ip, size):
    width, height = map(int, size.split("x"))
    with closing(HTTPConnection(ip, timeout=30)) as connection:
        connection.request("GET", f"/photo?size={size}&format=jpeg")
        with connection.getresponse() as response:
            if response.status != 200:
                detail = response.read(130).decode("utf-8", errors="replace")
                raise RuntimeError(f"CAM 返回 HTTP {response.status}，{detail}")
            length = int(response.getheader("X-Camera-Bytes", "0"))
            if not 4 <= length <= 1024 * 1024 or response.getheader("Content-Type") != "image/jpeg":
                raise RuntimeError("JPEG 帧格式异常")
            if (response.getheader("X-Camera-Format") != "jpeg"
                    or response.getheader("X-Camera-Width") != str(width)
                    or response.getheader("X-Camera-Height") != str(height)):
                raise RuntimeError("CAM 帧尺寸与所选档位不同")
            photo = response.read(length + 1)
            if len(photo) != length or crc32(photo) != int(response.getheader("X-Camera-Crc32", "-1")):
                raise RuntimeError("JPEG 帧长度或 CRC32 校验失败")
    with Image.open(BytesIO(photo), formats=("JPEG",)) as image:
        if image.size != (width, height):
            raise RuntimeError("JPEG 图片尺寸与所选档位不同")
        image.load()
    return photo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="AUTO", help="用 USB 只读查询板载地址")
    parser.add_argument("--camera-ip", type=IPv4Address, help="已知地址时直接走局域网")
    parser.add_argument("--size", choices=SIZES, default="2048x1536")
    parser.add_argument("--output", type=Path, help="新的 JPEG 文件路径")
    args = parser.parse_args()
    output = args.output or Path(f"esp32-cam-{args.size}.jpg")
    try:
        ip = str(args.camera_ip) if args.camera_ip else camera_address(args.port)
        photo = capture(ip, args.size)
        with output.open("xb") as file:
            file.write(photo)
    except (RobotError, RuntimeError, OSError, ValueError, HTTPException) as error:
        print(f"下载失败，{error}", file=sys.stderr)
        return 1
    print(f"JPEG {args.size}，{len(photo)} 字节，已保存 {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
