"""读取 38 kHz 解调式红外接收模块。按模块规格供电，OUT 使用 3.3 V 逻辑。"""

import argparse

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="开始接收遥控器按键")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pin", type=int, default=4)
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return

    with Robot(port=args.port) as robot:
        robot.start()
        robot.ir.set(args.pin)
        print("按遥控器，读取协议、地址、命令与重复帧标记")
        for _ in range(200):
            frame = robot.ir.read()
            if frame is not None:
                print(frame)
            robot.wait(0.05)


if __name__ == "__main__":
    main()
