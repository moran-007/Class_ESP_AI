"""实际读取按钮输入；先断电按核验图接GPIO与GND，运行约20秒加通信时间。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口；多个端口请教师核对。
BUTTON_PIN = 2  # 示例GPIO，须与本人的实际可用引脚和接线一致。

with Robot(port=PORT) as robot:
    robot.start()
    robot.digital.set(BUTTON_PIN, "input_pullup")
    for _ in range(100):
        print(robot.digital.read(BUTTON_PIN))
        robot.wait(0.2)

