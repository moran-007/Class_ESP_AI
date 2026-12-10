"""实际控制板载RGB的三段顺序灯光，用于时间轴观察；正常退出后熄灭。"""
from ai_robot import Robot

PORT = "AUTO"  # 仅一个候选USB串口；多个端口请教师核对。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("red")
    robot.wait(2)
    robot.led.color("green")
    robot.wait(3)
    robot.led.color("blue")
    robot.wait(1)

