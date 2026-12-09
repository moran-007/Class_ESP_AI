"""LED串限流电阻接pwm GPIO/GND；1kHz调光。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.gpio.setup(12, 'pwm')
    for duty in (0, 25, 50, 75, 100, 0):
        robot.pwm.write(12, duty)
        robot.wait(1)
