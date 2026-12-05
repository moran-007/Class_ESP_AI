"""SDK 0.9.1：用描述动作的函数名控制板载 RGB。只需 USB。"""
from ai_robot import Robot

PORT = "AUTO"

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.set_color("yellow", brightness=12)
    robot.wait(2)
    robot.led.set_rgb(red=12, green=5, blue=20)
    robot.wait(2)
    robot.led.off()
