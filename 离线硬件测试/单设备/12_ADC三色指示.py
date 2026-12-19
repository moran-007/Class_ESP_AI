"""用板载 RGB 区分电位器的低、中、高。

电位器两端接 3.3V 和 GND，中间脚接 GPIO1。固化后从低转到高，板载灯应红、黄、绿。
"""

from ai_robot import Program, Robot

PORT = "COM5"
ADC_PIN = 1
LOW_LIMIT, HIGH_LIMIT = 1250, 2800
LOW_COLOR, MID_COLOR, HIGH_COLOR = "red", "yellow", "green"
BRIGHTNESS = 8
POLL_SECONDS = 0.1
AUTOSTART = True

mid_or_high = Program().when_analog(
    ADC_PIN, "<", HIGH_LIMIT,
    then=Program().led.color(MID_COLOR, brightness=BRIGHTNESS),
    otherwise=Program().led.color(HIGH_COLOR, brightness=BRIGHTNESS),
)
flow = Program()
flow.analog.set(ADC_PIN)
flow.when_analog(
    ADC_PIN, "<", LOW_LIMIT,
    then=Program().led.color(LOW_COLOR, brightness=BRIGHTNESS),
    otherwise=mid_or_high,
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
