"""控制一条外接 GRB WS2812。按灯带规格独立供电，接共地并核对 DIN 电平。"""

import argparse

from ai_robot import Robot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="允许给灯带发送颜色")
    parser.add_argument("--port", default="AUTO")
    parser.add_argument("--pin", type=int, default=12)
    parser.add_argument("--count", type=int, default=8)
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return
    if not 1 <= args.count <= 60:
        parser.error("--count 须为 1～60")

    with Robot(port=args.port) as robot:
        robot.start()
        robot.ws2812.set(args.pin, args.count, brightness=16)
        robot.ws2812.fill(0, 40, 255)
        robot.wait(0.5)
        colors = (bytes((255, 0, 0)), bytes((0, 0, 255)))
        robot.ws2812.write(b"".join(colors[i % 2] for i in range(args.count)))
        robot.wait(0.5)
        robot.ws2812.release()


if __name__ == "__main__":
    main()
