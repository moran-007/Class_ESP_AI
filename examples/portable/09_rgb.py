'''
Author: 陌
Date: 2026-11-14 16:26:35
LastEditors: 陌
LastEditTime: 2026-12-03 20:25:52
'''
"""只需 USB。板载 RGB 先亮黄色，再亮自定义颜色，最后熄灭。"""
from ai_robot import Robot

PORT = "com5"  # 有多个 USB 串口时，填开发板的实际端口，例如 "COM5"。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("yellow")
    robot.wait(2)
    robot.led.set(red=12, green=25, blue=20)  # 每个分量为 0～32。
    robot.wait(2)
    robot.led.set(red=32, green=5, blue=20)  # 每个分量为 0～32。
    robot.wait(2)
    robot.led.set(red=19, green=25, blue=20)  # 每个分量为 0～32。
    robot.wait(2)
    robot.led.off()
