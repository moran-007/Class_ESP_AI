"""LED串限流电阻接配置的led GPIO与GND；运行表示接线完成。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.gpio.setup(12, 'output')
    for value in (1, 0, 1, 0):
        robot.gpio.write(12, value)
        robot.wait(1)
