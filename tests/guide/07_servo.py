"""先完成独立供电、共地及校准，首次卸下连杆；运行立即发90°。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT) as robot:
    robot.servo.set(pin=14)  # 默认名称test、SG90课堂校准预设。
    robot.start()
    robot.servo.move("test", 90)
    robot.wait(3)
