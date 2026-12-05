"""只需USB。按预设顺序展示两态节奏3轮；本课尚无按钮输入。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口时使用；多个端口请教师核对。

with Robot(port=PORT) as robot:
    robot.start()
    for _ in range(3):
        robot.led.color("green")  # 本作品约定为正常状态展示。
        robot.wait(2)
        robot.led.color("yellow")  # 本作品约定为求助状态展示。
        robot.wait(1)
        robot.led.color("off")  # 为每轮保留清楚的边界。
        robot.wait(1)

