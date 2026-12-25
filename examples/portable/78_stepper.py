"""用 STEP、DIR、EN 驱动步进电机做一小段加减速运动，先确认行程留有余量。"""

import argparse
from time import monotonic

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="允许步进电机运动")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--step", type=int)
    parser.add_argument("--dir", type=int)
    parser.add_argument("--enable", type=int)
    parser.add_argument("--enable-active-high", action="store_true", help="适用于 EN 高有效的驱动器")
    parser.add_argument("--steps", type=int, default=50, help="相对脉冲数，负值反向")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return
    if None in (args.step, args.dir, args.enable):
        parser.error("--run 需要填写实际接线的 --step、--dir、--enable")
    if not 1 <= abs(args.steps) <= 400:
        parser.error("此示例使用绝对值为 1～400 的 --steps")

    with Robot(port=args.port) as robot:
        robot.start()
        robot.stepper.set(args.step, args.dir, args.enable,
                          enable_active_low=not args.enable_active_high,
                          max_speed=120, acceleration=200)
        try:
            robot.stepper.move(args.steps)
            deadline = monotonic() + 6
            while monotonic() < deadline:
                status = robot.stepper.status()
                if status["state"] != "moving":
                    print(status)
                    break
                robot.wait(0.05)
            else:
                robot.stepper.stop()
                raise RuntimeError("本次步进示例等待超时")
        finally:
            robot.stepper.release()


if __name__ == "__main__":
    main()
