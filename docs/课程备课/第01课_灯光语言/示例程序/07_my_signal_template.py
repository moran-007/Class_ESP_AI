"""独立编程模板：只填写控制区，准备区保留。

先在任务单画目标时间轴，再用本人键盘写出至少两段颜色与等待指令。
pass是合法的空动作占位；替换两个pass后，灯光才会按你的设计变化。
本模板原样运行不产生灯光，是预期现象，不是设备故障。
"""
from ai_robot import Robot

PORT = "AUTO"  # 多个候选USB串口时，由教师确认实际端口。

with Robot(port=PORT) as robot:
    robot.start()

    # 以下是控制区；保持与robot.start()相同的缩进。
    # 第1段：自己写颜色指令和等待指令，替换这一行pass。
    pass
    # 第2段：自己写颜色指令和等待指令，替换这一行pass。
    pass
