"""显式 --run 后从同局域网 CAM 取一张 JPEG，打印帧信息。"""
import argparse

from ai_robot import RobotError, read_camera_frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", help="已启用网页取帧的 CAM 的局域网 IPv4 地址")
    parser.add_argument("--port", type=int, default=80, help="CAM 网页端口，通常为 80")
    parser.add_argument("--run", action="store_true", help="向指定 CAM 发起一次取帧请求")
    options = parser.parse_args()
    if not options.run:
        parser.print_help()
        return 0
    if not options.host:
        parser.error("取帧时须指定 --host")
    try:
        frame = read_camera_frame(options.host, port=options.port)
    except (RobotError, ValueError) as error:
        print("CAM 取帧失败：", error)
        return 1
    print(frame.to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
