"""两个独立 USB 控制会话并行更新板载灯。默认仅显示参数。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from time import monotonic

from ai_robot import Robot

PORTS = ("COM4", "COM5")


def light(robot):
    robot.led.set_rgb(red=3, green=8)
    return monotonic()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ports", nargs="*", default=PORTS)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if len(args.ports) != 2 or len({p.casefold() for p in args.ports}) != 2 or any(p.upper() == "AUTO" for p in args.ports):
        parser.error("请填写两个不同的明确串口")
    if not args.run:
        print("待连接串口", *args.ports)
        return

    with ExitStack() as stack:
        robots = [stack.enter_context(Robot(port=port)) for port in args.ports]
        for robot in robots:
            robot.start()
        with ThreadPoolExecutor(max_workers=2) as executor:
            completed = list(executor.map(light, robots))
        print(f"电脑收到两个回执的相差时间 {abs(completed[0] - completed[1]) * 1000:.1f} ms")
        robots[0].wait(0.8)


if __name__ == "__main__":
    main()
