"""填入个人标定后运行。LED串匹配电阻；ADC不得接5V。"""
from ai_robot import Robot

PORT = "AUTO"
PWM_PIN = 12  # 按教师核验的实际接线修改。
ADC_PIN = 1
LOW = None  # 低端多次读数上界加教师确认的关闭余量。
HIGH = None  # 本人实际可达到的高端标定值。
SAMPLES = 100


def to_duty(raw):
    if raw <= LOW:
        return 0
    value = (raw - LOW) * 100 // (HIGH - LOW)
    return max(0, min(100, value))


def main():
    if type(LOW) is not int or type(HIGH) is not int:
        raise ValueError("请先用个人实测数据填写整数LOW和HIGH，再运行。")
    if not 0 <= LOW < HIGH <= 4095:
        raise ValueError("须满足0 <= LOW < HIGH <= 4095，请教师复核标定。")
    if PWM_PIN == ADC_PIN:
        raise ValueError("ADC输入和PWM输出必须使用不同的已核验引脚。")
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
