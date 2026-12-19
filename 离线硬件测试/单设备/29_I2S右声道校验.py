"""INMP441 的 L/R 接 3.3V 选右声道。SCK 接 GPIO42、WS 接 41、SD 接 21，
3.3V 供电并共地。上电蓝灯灭后说话，峰值达到门槛时亮绿灯。
可将 MIC_CHANNEL 改为 left 作对照，保持 L/R 接线不变。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BCLK, WS, DIN = 42, 41, 21
MIC_CHANNEL = "right"
MIN_PEAK = 128
READY_SECONDS = 2
RECORD_SECONDS = 2
RESULT_SECONDS = 6

flow = Program()
flow.led.color("blue", brightness=8)
flow.wait(READY_SECONDS)
flow.led.off()
flow.test.audio("record", bclk=BCLK, ws=WS, din=DIN, mic_channel=MIC_CHANNEL,
                seconds=RECORD_SECONDS, min_peak=MIN_PEAK)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
