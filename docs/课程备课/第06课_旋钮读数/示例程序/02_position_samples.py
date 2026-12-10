"""每个位置放稳后按电脑回车；每处读取三次原始计数。"""
from ai_robot import Robot

PORT = "AUTO"
ADC_PIN = 1  # 教师确认3V3域接线、共地与引脚占用。
POSITIONS = ("左端", "中点", "右端")


def main():
    with Robot(port=PORT) as robot:
        robot.start()
        robot.analog.set(ADC_PIN)
        for position in POSITIONS:
            input("放到" + position + "，稳定后按回车：")
            for _ in range(3):
                print(position, robot.analog.read(ADC_PIN))
                robot.wait(0.5)


if __name__ == "__main__":
    main()
