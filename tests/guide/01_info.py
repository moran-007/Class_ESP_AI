"""只需USB：查看固件、保存配置、引脚能力与占用。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT, read_only=True) as robot:
    print(robot.get_info())
    print(robot.get_status())
    print(robot.config.get())
    for pin in robot.list_pins():
        print(pin)
