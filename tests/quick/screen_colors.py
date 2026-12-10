"""按实际接线改配置，依次显示红绿蓝白黑。"""
from ai_robot import Robot

PORT = "AUTO"
SCREEN = dict(panel="st7735s_128x160", sck=4, mosi=5, cs=15, dc=7, rst=6, backlight=16, rotation=1, brightness=60)

with Robot(port=PORT) as robot:
    robot.display.set(**SCREEN)
    robot.start()
    for color in ("red", "green", "blue", "white", "black"):
        print("屏幕颜色指令：", color)
        robot.display.fill(color)
        robot.wait(2)
