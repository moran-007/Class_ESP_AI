"""只读GPIO2上拉按钮，不发送舵机动作；按钮接GPIO2与GND，按下0、松开1。"""
from ai_robot import Robot

PORT = "AUTO"
BUTTON_PIN = 2
SAMPLES = 100
POLL_SECONDS = 0.2

with Robot(port=PORT) as robot:
    robot.start()
    robot.digital.set(BUTTON_PIN, "input_pullup")
    for _ in range(SAMPLES):
        value = robot.digital.read(BUTTON_PIN)
        print("按钮原始读数：", value)
        robot.wait(POLL_SECONDS)
