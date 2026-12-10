"""个人选做，只需USB。复制两组亮灭动作，先不使用循环。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个USB串口时，由教师核对并填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("yellow")
    robot.wait(1)
    robot.led.color("off")
    robot.wait(1)
    robot.led.color("yellow")
    robot.wait(1)
    robot.led.color("off")
    robot.wait(1)
