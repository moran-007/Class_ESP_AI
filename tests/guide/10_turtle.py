"""标准库Turtle：画好后点击发送按钮，关闭窗口恢复默认页。"""
import turtle
from ai_robot.turtle import finish

PORT = "AUTO"
screen = turtle.Screen()
pen = turtle.Turtle()
pen.pensize(5)
pen.color('orange')
for _ in range(5):
    pen.forward(180)
    pen.right(144)
pen.hideturtle()
finish(screen, port=PORT, panel="st7735s_128x160",
       sck=4, mosi=5, cs=15, dc=7, rst=6, backlight=16)
