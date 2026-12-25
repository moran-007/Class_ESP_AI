"""让悬空车轮以低占空比短时正转、反转，观察换向前的停顿。"""

import argparse

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="允许电机转动")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pwm", type=int, help="驱动器的高有效 PWM 信号脚")
    parser.add_argument("--dir", type=int, help="驱动器的 DIR 信号脚")
    parser.add_argument("--enable", type=int, help="可选使能信号脚")
    parser.add_argument("--enable-active-low", action="store_true")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return
    if args.pwm is None or args.dir is None:
        parser.error("--run 需要填写实际接线的 --pwm 和 --dir")

    with Robot(port=args.port) as robot:
        robot.start()
        robot.motor.set("test", pwm_pin=args.pwm, dir_pin=args.dir, enable_pin=args.enable,
                        enable_active_low=args.enable_active_low, timeout_ms=500, reversal_ms=200)
        try:
            print(robot.motor.write("test", 15))
            robot.wait(0.25)
            print(robot.motor.write("test", -15))
            robot.wait(0.35)
            print(robot.motor.stop("test"))
        finally:
            robot.motor.release("test")


if __name__ == "__main__":
    main()
