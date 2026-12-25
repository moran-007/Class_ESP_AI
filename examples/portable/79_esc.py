"""让传统 50 Hz 单向 ESC 在最低油门解锁后短时输出 5%。先卸下螺旋桨。"""

import argparse
from time import monotonic

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="允许电调解锁和电机转动")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pin", type=int, help="电调信号线连接的 GPIO")
    parser.add_argument("--idle-us", type=int, help="已确认的最低油门脉宽")
    parser.add_argument("--max-us", type=int, help="已确认的最高油门脉宽")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return
    if None in (args.pin, args.idle_us, args.max_us):
        parser.error("--run 需要填写实际的 --pin、--idle-us、--max-us")

    with Robot(port=args.port) as robot:
        robot.start()
        robot.esc.set(args.pin, idle_us=args.idle_us, max_us=args.max_us, timeout_ms=500)
        try:
            robot.esc.arm()
            deadline = monotonic() + 4
            while monotonic() < deadline:
                status = robot.esc.status()
                if status["state"] == "armed":
                    break
                if status["state"] != "arming":
                    raise RuntimeError(f"电调未解锁，状态为 {status['state']}")
                robot.wait(0.05)
            else:
                raise RuntimeError("电调解锁等待超时")
            print(robot.esc.write(5))
            robot.wait(0.2)
            print(robot.esc.disarm())
        finally:
            robot.esc.release()


if __name__ == "__main__":
    main()
