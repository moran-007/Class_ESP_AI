"""只需USB。板载RGB黄色亮1秒、熄灭1秒，执行一轮后结束。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口时使用；多个端口请教师核对。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("yellow")
    robot.wait(1)
    robot.led.color("off")
    robot.wait(1)

