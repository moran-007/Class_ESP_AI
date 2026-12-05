"""运行会立即请求关闸位置；匹配独立供电共地，先无连杆核验，开始时松开按钮并清空动作区。"""
from ai_robot import Robot

PORT = "AUTO"
SERVO_PIN = 14
BUTTON_PIN = 2
SERVO_NAME = "arm"  # 教师核对已有名称，沿用第9课映射。
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
CLOSED_ANGLE, OPEN_ANGLE = 60, 120  # 填写本人位置卡的核验值。
SAMPLES = 300
POLL_SECONDS = 0.1

with Robot(port=PORT) as robot:
    robot.servo.set(pin=SERVO_PIN, name=SERVO_NAME,
                    min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
                    min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
    robot.start()
    robot.digital.set(BUTTON_PIN, "input_pullup")
    robot.servo.move(SERVO_NAME, CLOSED_ANGLE)
    print("初始关闸指令：", CLOSED_ANGLE, "请观察实际杆位。")
    last_pressed = False  # 开始按松开状态处理，不是位置反馈。

    for _ in range(SAMPLES):
        value = robot.digital.read(BUTTON_PIN)
        pressed = value == 0  # 本接法：按下0，松开1。
        if pressed != last_pressed:
            if pressed:
                robot.servo.move(SERVO_NAME, OPEN_ANGLE)
                print("按下0 -> 开闸指令：", OPEN_ANGLE)
            else:
                robot.servo.move(SERVO_NAME, CLOSED_ANGLE)
                print("松开1 -> 关闸指令：", CLOSED_ANGLE)
            last_pressed = pressed
        robot.wait(POLL_SECONDS)

    robot.servo.release(SERVO_NAME)  # 停信号，不切外部电源，不保证机械归位。
