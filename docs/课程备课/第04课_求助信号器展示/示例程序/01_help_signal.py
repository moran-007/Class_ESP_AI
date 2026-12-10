"""实际控制求助信号器RGB：按住求助、松开正常；有限100次读取后正常退出。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口；多个端口请教师核对。
BUTTON_PIN = 2  # 示例GPIO，沿用本人已核验的实际引脚与接线。

with Robot(port=PORT) as robot:
    robot.start()
    robot.digital.set(BUTTON_PIN, "input_pullup")
    for _ in range(100):
        if robot.digital.read(BUTTON_PIN) == 0:
            robot.led.color("yellow")
        else:
            robot.led.color("green")
        robot.wait(0.2)

