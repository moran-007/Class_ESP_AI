"""保存后重新上电，MAX98357A 发一声短音，板载灯反馈驱动结果。运行会替换固化槽。"""

from ai_robot import Program, Robot

PORT = "COM5"
BCLK, WS, DOUT, SD = 42, 41, 40, 39
FREQUENCY, SECONDS, VOLUME = 440, 0.5, 15

flow = Program()
flow.test.audio("tone", bclk=BCLK, ws=WS, dout=DOUT, sd=SD,
                frequency=FREQUENCY, seconds=SECONDS, volume=VOLUME)
flow.wait(8)

with Robot(port=PORT) as robot:
    print(robot.program.save(flow, autostart=True))

print("关闭 USB 控制会话后重新上电。听短音，并观察板载灯。")
