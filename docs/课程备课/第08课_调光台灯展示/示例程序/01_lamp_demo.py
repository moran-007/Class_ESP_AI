"""成品展示仍由电脑运行。填入同套器材个人标定后使用。"""
from ai_robot import Robot

PORT = "AUTO"
PWM_PIN = 12  # 教师按实际接线核验，LED必须串匹配电阻。
ADC_PIN = 1  # 旋钮3V3/GND，中点到ADC，输入不得5V。
LOW = None  # 复制本人已复测的关闭阈值，不抄他人参数。
HIGH = None  # 复制本人可达到的高端标定值。
SAMPLES = 150


def to_duty(raw):
    if raw <= LOW:
        return 0
    value = (raw - LOW) * 100 // (HIGH - LOW)
    return max(0, min(100, value))


def main():
    if type(LOW) is not int or type(HIGH) is not int:
        raise ValueError("先填入本人实测整数LOW和HIGH，再运行展示。")
    if not 0 <= LOW < HIGH <= 4095:
        raise ValueError("须满足0 <= LOW < HIGH <= 4095，请教师复核。")
    if PWM_PIN == ADC_PIN:
        raise ValueError("ADC输入和PWM输出须使用不同的已核验引脚。")
    with Robot(port=PORT) as robot:
        robot.start()
        robot.analog.set(ADC_PIN)
        robot.pwm.set(PWM_PIN)
        try:
            for _ in range(SAMPLES):
                raw = robot.analog.read(ADC_PIN)
                duty = to_duty(raw)
                robot.pwm.write(PWM_PIN, duty)
                print("原始计数：", raw, "占空比：", duty, "%")
                robot.wait(0.2)
        finally:
            robot.pwm.write(PWM_PIN, 0)


if __name__ == "__main__":
    main()
