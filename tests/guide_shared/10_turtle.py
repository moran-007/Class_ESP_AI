"""标准库Turtle：画好后点击发送按钮，关闭窗口恢复默认页。"""
import turtle
from _board import PORT, SCREEN  # 读取本工程共享接线，暂不打开 USB。
from ai_robot.turtle import finish
screen = turtle.Screen()
pen = turtle.Turtle()
pen.pensize(5)
pen.color('orange')
for _ in range(5):
    pen.forward(180)
    pen.right(144)
pen.hideturtle()
finish(screen, port=PORT, **SCREEN)
