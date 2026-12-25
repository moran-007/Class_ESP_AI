"""读取空闲 ADC1 引脚上的已知低压信号。先核对输入电压、量程和共地。"""

import argparse

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="连接开发板并读取 ADC")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pin", type=int, default=4)
    parser.add_argument("--attenuation", type=float, choices=(0, 2.5, 6, 12), default=12)
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return

    with Robot(port=args.port) as robot:
        robot.start()
        robot.analog.set(args.pin)
        print("原始值", robot.analog.read(args.pin))
        print("校准 mV", robot.analog.read_mv(args.pin, samples=16, filter="median",
                                            attenuation_db=args.attenuation))


if __name__ == "__main__":
    main()
