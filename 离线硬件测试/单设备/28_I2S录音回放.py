"""上电后，蓝灯灭时说话，随后听功放回放。麦克风和功放共用
BCLK(GPIO42) 与 WS(GPIO41)，麦克风 SD 接 21、L/R 接地，功放 DIN 接 40、
SD/EN 接 39。按模块规格供电并共地，喇叭接 SPK+ 和 SPK-。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BCLK, WS, DIN, DOUT, SD = 42, 41, 21, 40, 39
VOLUME = 20
MIN_PEAK = 64
READY_SECONDS = 2
RECORD_SECONDS = 2
RESULT_SECONDS = 6

flow = Program()
flow.led.color("blue", brightness=8)
flow.wait(READY_SECONDS)
flow.led.off()
flow.test.audio("echo", bclk=BCLK, ws=WS, din=DIN, dout=DOUT, sd=SD,
                mic_channel="left", volume=VOLUME, seconds=RECORD_SECONDS, min_peak=MIN_PEAK)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
