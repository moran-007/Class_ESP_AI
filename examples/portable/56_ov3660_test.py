"""启动 CAM 取图并校验 OV3660，测试 JPEG 和 RGB565，可保存样张。"""

import argparse
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
import sys
from time import monotonic

from ai_robot import ProtocolError, Robot, RobotError


PORT = "AUTO"


def sample(robot, transport, requested, count):
    robot.camera.set(model="ov3660", format=requested)
    source = robot.camera.stream(timeout=15) if transport == "wifi" else nullcontext(robot.camera)
    with source as camera:
        started = monotonic()
        for index in range(1, count + 1):
            shot = camera.capture()
            if requested == "auto" and shot.pixel_format != "jpeg":
                raise ProtocolError("OV3660 自动模式未返回原生 JPEG")
            frame = shot.frame
            print(f"{index}/{count} OV3660 PID 0x{shot.sensor_pid:04x} "
                  f"{shot.pixel_format.upper()} {frame.width}×{frame.height}，"
                  f"{shot.received_bytes} 字节", flush=True)
        print(f"{count} 帧校验通过，用时 {monotonic() - started:.2f} 秒", flush=True)
    return shot


def save_sample(shot, directory):
    from PIL import Image

    directory.mkdir(parents=True, exist_ok=True)
    frame = shot.frame
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = directory / f"ov3660-{shot.pixel_format}-{frame.width}x{frame.height}-{stamp}.png"
    with path.open("xb") as file, Image.frombytes("RGB", (frame.width, frame.height), frame.pixels) as image:
        image.save(file, format="PNG")
    print(f"PNG 样张 {path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT, help="ESP32 的 USB 串口，默认自动识别")
    parser.add_argument("--transport", choices=("usb", "wifi"), default="usb", help="取帧链路，Wi-Fi 仍需 USB 控制会话")
    parser.add_argument("--format", choices=("both", "auto", "jpeg", "rgb565"), default="both")
    parser.add_argument("--count", type=int, default=1, help="每种格式的帧数，1～20")
    parser.add_argument("--output-dir", type=Path, help="每种格式保存末帧为原尺寸 PNG")
    args = parser.parse_args()
    if not 1 <= args.count <= 20:
        parser.error("--count 须为 1～20")
    formats = ("jpeg", "rgb565") if args.format == "both" else (args.format,)
    failed = False
    try:
        with Robot(port=args.port, timeout=15) as robot:
            for requested in formats:
                print(f"测试 {args.transport.upper()} / {requested}", flush=True)
                try:
                    shot = sample(robot, args.transport, requested, args.count)
                    if args.output_dir is not None:
                        save_sample(shot, args.output_dir)
                except (RobotError, OSError) as error:
                    print(f"{requested} 测试失败，{error}", file=sys.stderr, flush=True)
                    failed = True
    except (RobotError, OSError) as error:
        print(f"无法完成 CAM 测试，{error}", file=sys.stderr)
        return 1
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
