"""默认演示上拉按键消抖。用 --pulse 改测空闲输入脚上的 3.3 V 逻辑脉冲。"""

import argparse

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="连接开发板并读取输入")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pin", type=int, default=13)
    parser.add_argument("--pulse", action="store_true", help="改用已接好的脉冲源")
    parser.add_argument("--level", type=int, choices=(0, 1), default=1)
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return

    with Robot(port=args.port) as robot:
        robot.start()
        if args.pulse:
            robot.digital.set(args.pin)
            print("脉宽 μs", robot.digital.pulse_in(args.pin, level=args.level))
        else:
            robot.digital.set(args.pin, pull="up", debounce_ms=20, edge="both")
            print("按键另一端接 GND，按下时为低电平")
            for _ in range(100):
                report = robot.digital.edges(args.pin)
                for event in report["events"]:
                    print(event)
                robot.wait(0.05)


if __name__ == "__main__":
    main()
