"""旋钮两端接3V3/GND，滑动输出到ADC；不得输入5V。"""
from ai_robot import Robot

PORT = "AUTO"
ADC_PIN = 1  # 可改参考脚，以教师核验的实际接线为准。
SAMPLES = 20


def main():
    with Robot(port=PORT) as robot:
        robot.start()
        robot.analog.set(ADC_PIN)
        for _ in range(SAMPLES):
            raw = robot.analog.read(ADC_PIN)
            print("ADC原始计数：", raw)
            robot.wait(0.5)


if __name__ == "__main__":
    main()
