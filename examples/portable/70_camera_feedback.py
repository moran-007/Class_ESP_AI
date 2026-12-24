"""显式 --run 后从 CAM 取帧，在电脑识别，并短暂点亮指定 USB 板的板载 RGB。"""
import argparse
from ipaddress import IPv4Address
from time import monotonic

from ai_robot import Robot, RobotError, Vision, VisionGate, read_camera_frame

_MAX_AGE = 1.5
_MAX_FLASH_SECONDS = .15


def run_feedback(robot, vision, options):
    gate = VisionGate({options.label: options.color}, stable_frames=2, max_age=_MAX_AGE)
    robot.led.off()
    for _ in range(options.samples):
        try:
            frame = read_camera_frame(str(options.host), port=options.camera_port, timeout=options.timeout)
        except RobotError as error:
            gate.reset()
            print("本次未取得 CAM 画面", error)
            robot.wait(.1)
            continue

        result = vision.image(frame)
        try:
            color = gate.update(frame, result)
        finally:
            result["image"].close()
        expires = frame.captured_at + _MAX_AGE
        if color is not None and monotonic() < expires:
            robot.led.color(color, brightness=8)
            try:
                remaining = expires - monotonic()
                if remaining > 0:
                    robot.wait(min(_MAX_FLASH_SECONDS, remaining))
            finally:
                robot.led.off()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="明确启用局域网取帧和 USB 灯光反馈")
    parser.add_argument("--host", type=IPv4Address, help="相机板的局域网 IPv4 地址")
    parser.add_argument("--camera-port", type=int, default=80, help="相机板网页端口")
    parser.add_argument("--port", help="用于反馈的教学板串口，例如 COM5")
    parser.add_argument("--samples", type=int, default=12, help="最多尝试取帧 1～60 次")
    parser.add_argument("--timeout", type=float, default=3., help="单次相机请求的网络时限，最多 6 秒")
    parser.add_argument("--label", default="banana", help="允许触发反馈的精确模型标签")
    parser.add_argument("--color", choices=("red", "green", "blue", "yellow", "white"), default="yellow")
    parser.add_argument("--model", help="可选的本地课堂 NPZ 图像模型")
    options = parser.parse_args()
    if not options.run:
        parser.print_help()
        return 0
    if (options.host is None or not options.port or options.port.strip().upper() in ("", "AUTO")
            or not options.label.strip()):
        parser.error("启用反馈需要指定 --host 和 --port，并使用非空标签")
    if not 1 <= options.samples <= 60 or not 1 <= options.camera_port <= 65535 or not 0 < options.timeout <= 6:
        parser.error("samples 须为 1～60，camera-port 须为 1～65535，timeout 须为 (0,6] 秒")
    try:
        with Vision(image_model=options.model) as vision, Robot(port=options.port) as robot:
            robot.start()
            run_feedback(robot, vision, options)
    except (RobotError, RuntimeError, ValueError, OSError) as error:
        print("反馈运行失败", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
