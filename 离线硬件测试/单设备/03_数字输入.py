"""按钮按下亮，松开灭。

GPIO2 经按钮接 GND。GPIO12 经 330 Ω 电阻接 LED 正极，LED 负极接 GND。
保存并重启后按压按钮，观察外接 LED。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN, LED_PIN = 2, 12
BUTTON_MODE, PRESSED = "input_pullup", 0
LED_ON, LED_OFF = 1, 0
POLL_SECONDS = 0.08
AUTOSTART = True

flow = Program()
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.digital.set(LED_PIN, "output")
flow.when_digital(
    BUTTON_PIN, PRESSED,
    then=Program().digital.write(LED_PIN, LED_ON),
    otherwise=Program().digital.write(LED_PIN, LED_OFF),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
