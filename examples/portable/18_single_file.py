"""仅需USB；修改PORT和GPIO后运行，不包含任何网络凭据。"""
from ai_robot import Robot

PORT = "AUTO"

with Robot(port=PORT) as robot:
    print(robot.get_info())
    robot.led.set_color("cyan")
    robot.wait(2)
