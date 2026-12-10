"""模拟信号接adc GPIO并共地；须处于3.3V域允许范围，不接5V。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.gpio.setup(1, 'input')
    for _ in range(10):
        print(robot.adc.read(1))
        robot.wait(0.5)
