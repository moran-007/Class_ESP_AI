"""只读查询设备与引脚信息，不接管或停止正在运行的固化程序。"""
from ai_robot import Robot

PORT = "COM5"


def main(port=PORT):
    with Robot(port=port, read_only=True) as robot:
        print(robot.get_info())
        for pin in robot.list_pins():
            print(pin)


if __name__ == "__main__":
    main()
