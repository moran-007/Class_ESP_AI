"""实际控制RGB：本上拉接法按住求助色、松开正常色；有限100次读取后退出。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口；多个端口请教师核对。
BUTTON_PIN = 2  # 示例GPIO，须与本人的实际可用引脚和接线一致。

with Robot(port=PORT) as robot:
    robot.start()
    robot.digital.set(BUTTON_PIN, "input_pullup")
    for _ in range(100):
        if robot.digital.read(BUTTON_PIN) == 0:
            robot.led.color("yellow")
        else:
            robot.led.color("green")
        robot.wait(0.2)

