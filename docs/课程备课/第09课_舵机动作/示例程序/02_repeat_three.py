"""运行会立即请求位置A并在A/B间重复三轮；首次无连杆，独立供电共地，两个位置由教师核验。"""
from ai_robot import Robot

PORT = "AUTO"
SERVO_PIN = 14
SERVO_NAME = "arm"
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
POSITION_A, POSITION_B = 60, 120  # 须与本人核验的位置卡一致。
WAIT_SECONDS = 3  # 做对照时只改这一项，不改两个位置。
CYCLES = 3

with Robot(port=PORT) as robot:
    robot.servo.set(pin=SERVO_PIN, name=SERVO_NAME,
                    min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
                    min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
    robot.start()
    for _ in range(CYCLES):
        robot.servo.move(SERVO_NAME, POSITION_A)
        print("A指令：", POSITION_A)
        robot.wait(WAIT_SECONDS)
        robot.servo.move(SERVO_NAME, POSITION_B)
        print("B指令：", POSITION_B)
        robot.wait(WAIT_SECONDS)
    robot.servo.release(SERVO_NAME)
