"""按钮使能 RGB 三色循环。GPIO2 经按钮接 GND。

保存并重启后，按住按钮观察红、绿、蓝。松开后本轮走完会熄灭。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN = 2
BUTTON_MODE, PRESSED = "input_pullup", 0
COLORS = ("red", "green", "blue")
BRIGHTNESS = 8  # 板载 RGB 亮度 0～32。
COLOR_SECONDS = 0.45
POLL_SECONDS = 0.08
AUTOSTART = True

cycle = Program()
for color in COLORS:
    cycle.led.color(color, brightness=BRIGHTNESS)
    cycle.wait(COLOR_SECONDS)

flow = Program()
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.when_digital(BUTTON_PIN, PRESSED, then=cycle, otherwise=Program().led.off())
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
