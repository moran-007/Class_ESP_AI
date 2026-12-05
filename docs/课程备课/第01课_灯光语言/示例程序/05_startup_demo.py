"""教师开场演示：有限的启动灯光序列，不使用循环或快速闪烁。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个候选USB串口时，由教师确认实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("blue")
    robot.wait(1)
    robot.led.color("green")
    robot.wait(1)
    robot.led.color("yellow")
    robot.wait(1)
    robot.led.color("white")
    robot.wait(2)
    robot.led.color("off")
    robot.wait(1)
    robot.led.color("green")
    robot.wait(2)
