"""教师混光演示：三原色、红绿混黄、红蓝混光、三色混白。

本课学员只需掌握color颜色名称；set三通道作为观察拓展，不要求照写。
当前SDK的set每通道整数范围0..32，取16控制亮度。
"""
from ai_robot import Robot

PORT = "AUTO"  # 多个候选USB串口时，由教师确认实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("red")
    robot.wait(1)
    robot.led.color("green")
    robot.wait(1)
    robot.led.color("blue")
    robot.wait(1)
    robot.led.set(red=16, green=16, blue=0)
    robot.wait(2)
    robot.led.set(red=16, green=0, blue=16)
    robot.wait(2)
    robot.led.set(red=16, green=16, blue=16)
    robot.wait(2)
