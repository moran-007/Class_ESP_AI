"""只需USB：板载RGB自定义颜色，分量范围0～32。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color('yellow')
    robot.wait(2)
    robot.led.set(red=12, green=5, blue=20)
    robot.wait(2)
    robot.led.off()
