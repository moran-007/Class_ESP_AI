"""Pillow绘图后适配整屏发送；依赖安装脚本中的drawing扩展。"""
from ai_robot import Robot
from PIL import Image, ImageDraw
from _board import PORT, SCREEN

with Image.new('RGB', (160, 128), '#10263a') as image:
    ImageDraw.Draw(image).ellipse((40, 24, 120, 104), fill='orange')
    with Robot(port=PORT) as robot:
        robot.display.set(**SCREEN)
        robot.start()
        robot.display.image(image)
        robot.wait(10)
