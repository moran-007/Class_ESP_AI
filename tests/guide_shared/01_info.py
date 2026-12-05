"""只需USB：查看固件、保存配置、引脚能力与占用。"""
from ai_robot import Robot
from _board import PORT

with Robot(port=PORT, read_only=True) as robot:
    print(robot.get_info())
    print(robot.get_status())
    print(robot.config.get())
    for pin in robot.list_pins():
        print(pin)
