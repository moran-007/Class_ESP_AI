"""外接四位 SDMMC，插入可写 FAT 测试卡。每次启动会在卡上新建一个测试目录，
写入 UTF-8 文本并读回按字节比较，一致亮绿灯。通过只读 USB 查询测试回执
可看到文件路径。等绿灯后断电取卡，可在电脑上查看文本。
"""

from ai_robot import Program, Robot

PORT = "COM5"
CLK, CMD, D0, D1, D2, D3, CD = 1, 8, 13, 2, 9, 12, 5
FREQUENCY_KHZ = 20000
TEXT = "ESP32 单板离线读写\n温度=25.0\n"  # 1～128 个 UTF-8 字节。
RESULT_SECONDS = 6

flow = Program()
flow.test.sd("files", clk=CLK, cmd=CMD, d0=D0, d1=D1, d2=D2, d3=D3,
             cd=CD, frequency_khz=FREQUENCY_KHZ, text=TEXT)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
