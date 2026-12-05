'''
Author: 陌
Date: 2026-11-19 11:05:47
LastEditors: 陌
LastEditTime: 2026-11-19 11:22:07
'''
"""单文件示例：想配网时取消两行注释，平时直接运行硬件代码。"""
from getpass import getpass

from ai_robot import Robot

with Robot(port="COM5") as robot:
    status = robot.setwifi("BELL_3号", getpass("qj1234560"))
    print("配网：", status["provisioning"], "IP：", status["ip"] or "未取得")
    robot.led.color("cyan")
    robot.wait(2)
