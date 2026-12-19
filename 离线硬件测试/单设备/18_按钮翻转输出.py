"""按一下切换 LED，按住时保持当前状态。

GPIO2 经按钮接 GND。GPIO12 经 330 Ω 电阻接 LED，负极接 GND。
固化后重启默认灭。按下并松开一次点亮，再按一次熄灭。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN, LED_PIN = 2, 12
BUTTON_MODE, PRESSED = "input_pullup", 0
LED_ON, LED_OFF = 1, 0
POLL_SECONDS = 0.08
AUTOSTART = True

flip = Program()
flip.when_variable(
    "lit", "==", 0,
    then=Program().variables.set("lit", 1),
    otherwise=Program().variables.set("lit", 0),
)
flip.variables.set("held", 1)
down = Program().when_variable("held", "==", 0, then=flip)
up = Program().variables.set("held", 0)

flow = Program()
flow.variables.integer("lit", start=0)
flow.variables.integer("held", start=0)
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.digital.set(LED_PIN, "output")
flow.when_digital(BUTTON_PIN, PRESSED, then=down, otherwise=up)
flow.when_variable(
    "lit", "==", 1,
    then=Program().digital.write(LED_PIN, LED_ON),
    otherwise=Program().digital.write(LED_PIN, LED_OFF),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
