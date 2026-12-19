"""上电后，MAX98357A 功放播放一次测试音。BCLK 接 GPIO42、LRC 接 41、
DIN 接 40、SD/EN 接 39，功放与板共地，喇叭接 SPK+ 和 SPK-。
绿灯表示发送完成，请听是否清晰；红灯时查看 Program 的测试回执。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BCLK, WS, DOUT, SD = 42, 41, 40, 39
VOLUME = 15
FREQUENCY = 440
SECONDS = 0.5
RESULT_SECONDS = 6

flow = Program()
flow.test.audio("tone", bclk=BCLK, ws=WS, dout=DOUT, sd=SD,
                volume=VOLUME, frequency=FREQUENCY, seconds=SECONDS)
flow.wait(RESULT_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
