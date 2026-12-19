"""电位器超过阈值，外接 LED 点亮。

电位器两端接 3.3V 和 GND，中间脚接 ADC GPIO1。GPIO12 经 330 Ω 电阻接 LED，负极接 GND。
保存并重启后转动电位器，用 LED 观察 ADC 阈值两侧。
"""

from ai_robot import Program, Robot

PORT = "COM5"
ADC_PIN, LED_PIN = 1, 12
THRESHOLD = 2048  # ADC 原始值 0～4095。
LED_ON, LED_OFF = 1, 0
POLL_SECONDS = 0.1
AUTOSTART = True

flow = Program()
flow.analog.set(ADC_PIN)
flow.digital.set(LED_PIN, "output")
flow.when_analog(
    ADC_PIN, ">=", THRESHOLD,
    then=Program().digital.write(LED_PIN, LED_ON),
    otherwise=Program().digital.write(LED_PIN, LED_OFF),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
