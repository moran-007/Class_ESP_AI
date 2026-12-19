"""下拉输入测试。GPIO2 经按钮接 3.3V。

重启后松开应熄灯，按下读到高电平时板载 RGB 亮蓝灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN = 2
BUTTON_MODE, PRESSED = "input_pulldown", 1
PRESSED_COLOR = "blue"
BRIGHTNESS = 8
POLL_SECONDS = 0.08
AUTOSTART = True

flow = Program()
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.when_digital(
    BUTTON_PIN, PRESSED,
    then=Program().led.color(PRESSED_COLOR, brightness=BRIGHTNESS),
    otherwise=Program().led.off(),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
