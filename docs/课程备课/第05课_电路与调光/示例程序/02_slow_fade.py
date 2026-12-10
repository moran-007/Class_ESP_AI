"""两轮慢调光；每档等待不是PWM本身的周期。"""
from ai_robot import Robot

PORT = "AUTO"
PWM_PIN = 12  # 教师核验接线、限流电阻与引脚占用。
LEVELS = (0, 20, 40, 60, 80, 100, 80, 60, 40, 20, 0)
HOLD_SECONDS = 0.3


def main():
    with Robot(port=PORT) as robot:
        robot.start()
        robot.pwm.set(PWM_PIN)
        try:
            for _ in range(2):
                for duty in LEVELS:
                    robot.pwm.write(PWM_PIN, duty)
                    robot.wait(HOLD_SECONDS)
        finally:
            robot.pwm.write(PWM_PIN, 0)


if __name__ == "__main__":
    main()
