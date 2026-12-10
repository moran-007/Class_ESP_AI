"""故障侦探练习：本文件故意保留一处等待参数错误。

先复制为个人文件再运行。预期：红灯约1秒，随后蓝色，程序报告错误。
蓝色之后缺少有效等待，可能很快熄灭；不要把看清蓝色作为成功要求。
请根据错误提示与本课学过的参数类型，找到并只修复那一处错误。
修好后再次预测、运行、观察并验证。当前SDK会尝试在异常退出时清理会话。
"""
from ai_robot import Robot

PORT = "AUTO"  # 多个候选USB串口时，由教师确认实际端口。

with Robot(port=PORT) as robot:
    robot.start()
    robot.led.color("red")
    robot.wait(1)
    robot.led.color("blue")
    robot.wait("1")  # 设计目标：让蓝灯保持约1秒。请验证是否达成。
