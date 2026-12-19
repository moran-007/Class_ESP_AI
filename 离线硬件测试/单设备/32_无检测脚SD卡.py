"""外接没有 CD 脚的四位 SDMMC 卡座，共地。先插卡再上电。
板端直接初始化并读首扇区，成功亮绿灯，初始化或读取失败亮红灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
CLK, CMD, D0, D1, D2, D3 = 1, 8, 13, 2, 9, 12
CD = -1
FREQUENCY_KHZ = 10000
RESULT_SECONDS = 6

flow = Program()
flow.test.sd("probe", clk=CLK, cmd=CMD, d0=D0, d1=D1, d2=D2, d3=D3,
             cd=CD, frequency_khz=FREQUENCY_KHZ)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
