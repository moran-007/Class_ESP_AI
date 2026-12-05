"""只需USB。板载RGB亮灭完整重复3轮，正常退出后停止输出。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口时使用；多个端口请教师核对。

with Robot(port=PORT) as robot:
    robot.start()
    for _ in range(3):
        robot.led.color("yellow")
        robot.wait(1)
        robot.led.color("off")
        robot.wait(1)

