"""复核本人的端点；旋钮3V3/GND供电，中点到ADC，不接5V。"""
from ai_robot import Robot

PORT = "AUTO"
ADC_PIN = 1  # 教师按实际接线核对。


def main():
    with Robot(port=PORT) as robot:
        robot.start()
        robot.analog.set(ADC_PIN)
        for position in ("准备作为关闭的低读数端", "高读数端"):
            input("旋钮放到" + position + "，放稳后回车：")
            for _ in range(3):
                print(position, robot.analog.read(ADC_PIN))
                robot.wait(0.5)


if __name__ == "__main__":
    main()
