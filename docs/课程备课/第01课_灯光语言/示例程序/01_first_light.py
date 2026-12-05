"""只需USB。板载RGB亮红色约2秒，程序正常结束后熄灭。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个USB串口时，由教师核对并填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("red")
    robot.wait(2)
