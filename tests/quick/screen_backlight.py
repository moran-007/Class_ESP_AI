"""仅测试 BLK 已接 GPIO 的屏幕，接线写在 SCREEN。"""
from ai_robot import Robot

PORT = "AUTO"
SCREEN = dict(panel="st7735s_128x160", sck=4, mosi=5, cs=15, dc=7, rst=6, backlight=16, rotation=1, brightness=60)

if SCREEN["backlight"] == -1:
    raise SystemExit("未配置背光GPIO：7针屏或BLK固定接电源时不支持此调光测试。")
with Robot(port=PORT) as robot:
    robot.display.set(**SCREEN)
    robot.start()
    robot.display.fill("white")
    for percent in (20, 60, 100, 60):
        print("背光指令：", percent, "%")
        robot.display.brightness(percent)
        robot.wait(2)
