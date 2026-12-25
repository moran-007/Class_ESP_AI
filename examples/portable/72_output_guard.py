"""用带限流电阻的 LED 观察板端输出超时。选择与接线匹配的空闲 GPIO。"""

import argparse

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="允许输出到所选 GPIO")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pin", type=int, default=12)
    parser.add_argument("--pwm", action="store_true", help="用 PWM 输出演示")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return

    with Robot(port=args.port) as robot:
        robot.start()
        if args.pwm:
            robot.pwm.set(args.pin, frequency=1000, timeout_ms=500, safe_level=0)
            robot.pwm.write(args.pin, 30.5)
        else:
            robot.digital.set(args.pin, "output", initial=1, timeout_ms=500, safe_level=0)
        robot.wait(0.8)
        print(next(item for item in robot.get_status()["gpio"] if item["pin"] == args.pin))
        robot.digital.release(args.pin)


if __name__ == "__main__":
    main()
