"""按钮接 GPIO2 和 GND，GPIO12 经限流电阻接 LED；按下亮、松开灭。"""
from ai_robot import Robot

PORT = "AUTO"

PIN = 2
LED_PIN = 12
with Robot(port=PORT) as robot:
    robot.start()
    robot.digital.set(PIN, "input_pullup")
    robot.digital.set(LED_PIN, "output")

    for _ in range(20):
        pressed = robot.digital.read(PIN) == 0
        print("按下" if pressed else "松开")
        robot.digital.write(LED_PIN, int(pressed))
        robot.wait(0.5)
