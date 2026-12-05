"""运行会立即请求位置A，再请求B；独立匹配供电并共地，首次无连杆，参数先由教师核验。"""
from ai_robot import Robot

PORT = "AUTO"
SERVO_PIN = 14
SERVO_NAME = "arm"  # 若此引脚已有映射，教师填写已有名称。
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
POSITION_A, POSITION_B = 60, 120  # 候选示例值，教师按本台实物确认。
WAIT_SECONDS = 3

with Robot(port=PORT) as robot:
    robot.servo.set(pin=SERVO_PIN, name=SERVO_NAME,
                    min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
                    min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
    robot.start()
    robot.servo.move(SERVO_NAME, POSITION_A)
    print("已请求A指令：", POSITION_A, "请另记实际方向。")
    robot.wait(WAIT_SECONDS)
    robot.servo.move(SERVO_NAME, POSITION_B)
    print("已请求B指令：", POSITION_B, "请另记实际方向。")
    robot.wait(WAIT_SECONDS)
    robot.servo.release(SERVO_NAME)  # 停信号，不切断外部电源，不保证归位。
