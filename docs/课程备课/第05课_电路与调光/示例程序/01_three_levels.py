"""外接LED须串联教师匹配的电阻；断电核线后运行。"""
from ai_robot import Robot

PORT = "AUTO"
PWM_PIN = 12  # 可改参考脚，以教师核验的实际接线为准。


def main():
    with Robot(port=PORT) as robot:
        robot.start()
        robot.pwm.set(PWM_PIN)
        try:
            for duty in (0, 25, 50, 75, 100, 0):
                robot.pwm.write(PWM_PIN, duty)
                print("占空比：", duty, "%")
                robot.wait(2)
        finally:
            robot.pwm.write(PWM_PIN, 0)


if __name__ == "__main__":
    main()
