"""只需USB。蓝色表示准备，绿色表示欢迎；正常结束后熄灭。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个USB串口时，由教师核对并填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("blue")
    robot.wait(1)
    robot.led.color("green")
    robot.wait(3)
