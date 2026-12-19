"""上电后，INMP441 录音并检查峰值。麦克风 SCK 接 GPIO42、WS 接 41、
SD 接 21，3.3V 供电并共地，L/R 接 GND。蓝灯灭时对着麦克风说话。
峰值达到门槛亮绿灯，峰值太低亮红灯。可分别安静、说话后比较回执。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BCLK, WS, DIN = 42, 41, 21
MIC_CHANNEL = "left"
MIN_PEAK = 128  # PCM 峰值门槛，按麦克风和距离微调。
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
