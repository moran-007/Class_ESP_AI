"""Pillow绘图后适配整屏发送；依赖安装脚本中的drawing扩展。"""
from ai_robot import Robot
from PIL import Image, ImageDraw

PORT = "AUTO"

with Image.new('RGB', (160, 128), '#10263a') as image:
    ImageDraw.Draw(image).ellipse((40, 24, 120, 104), fill='orange')
    with Robot(port=PORT) as robot:
        robot.display.set(panel="st7735s_128x160", sck=4, mosi=5, cs=15, dc=7, rst=6, backlight=16, rotation=1)
        robot.start()
        robot.display.image(image)
        robot.wait(10)
