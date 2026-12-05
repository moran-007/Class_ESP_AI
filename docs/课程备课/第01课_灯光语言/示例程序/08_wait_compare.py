"""同一颜色的等待对比：绿灯分别保持约0.5、1、3秒。

蓝灯1秒仅作分隔，不计入三段绿灯的对比时间。全部按顺序写出，不用循环。
"""
from ai_robot import Robot

PORT = "AUTO"  # 多个候选USB串口时，由教师确认实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("green")
    robot.wait(0.5)
    robot.led.color("blue")
    robot.wait(1)
    robot.led.color("green")
    robot.wait(1)
    robot.led.color("blue")
    robot.wait(1)
    robot.led.color("green")
    robot.wait(3)
