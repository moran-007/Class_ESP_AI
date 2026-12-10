'''
Author: 陌
Date: 2026-11-08 16:53:48
LastEditors: 陌
LastEditTime: 2026-11-08 17:10:37
'''
"""板载 RGB 先亮黄灯，再亮自定义 RGB 和蓝灯，最后熄灭。"""
from ai_robot import Robot

PORT = "AUTO"

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("yellow")
    robot.wait(2)
    robot.led.set(red=18, green=28, blue=32)  # 原配色按比例缩放到 0～32。
    robot.wait(2)
    robot.led.color("blue")
    robot.wait(2)
    robot.led.off()
