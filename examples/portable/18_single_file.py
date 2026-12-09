"""仅查询USB设备身份；按自己的电脑修改PORT，不含网络凭据。"""
from ai_robot import Robot

PORT = "AUTO"

with Robot(port=PORT, read_only=True) as robot:
    print(robot.get_info())
