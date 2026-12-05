"""按钮接button GPIO/GND；LED经限流电阻接led GPIO/GND。"""
from ai_robot import Robot

PORT = "AUTO"  # 多个 USB 串口时填写实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.gpio.setup(2, 'input_pullup')
    robot.gpio.setup(12, 'output')
    for _ in range(30):
        pressed = robot.gpio.read(2) == 0
        robot.gpio.write(12, int(pressed))
        print('按下' if pressed else '松开')
        robot.wait(0.5)
