"""外接四位 SDMMC，按 GPIO 映射接 CLK、CMD、D0～D3 和低有效 CD，共地。
插卡上电时，检测到卡且读到首扇区后亮绿灯。断电取卡再上电，预期亮红灯。
本例只读首扇区。
"""

from ai_robot import Program, Robot

PORT = "COM5"
CLK, CMD, D0, D1, D2, D3, CD = 1, 8, 13, 2, 9, 12, 5
FREQUENCY_KHZ = 20000
RESULT_SECONDS = 6

flow = Program()
flow.test.sd("probe", clk=CLK, cmd=CMD, d0=D0, d1=D1, d2=D2, d3=D3,
             cd=CD, frequency_khz=FREQUENCY_KHZ)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
