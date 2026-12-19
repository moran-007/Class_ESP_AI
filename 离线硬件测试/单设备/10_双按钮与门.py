"""两个按钮都按下才点亮外接 LED。

GPIO2、GPIO18 分别经按钮接 GND。GPIO12 经 330 Ω 电阻接 LED，负极接 GND。
重启后依次试都松开、只按一个、两个都按，只有最后一种应亮灯。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_A, BUTTON_B, LED_PIN = 2, 18, 12
BUTTON_MODE, PRESSED = "input_pullup", 0
LED_ON, LED_OFF = 1, 0
POLL_SECONDS = 0.08
AUTOSTART = True

on = Program().digital.write(LED_PIN, LED_ON)
off = Program().digital.write(LED_PIN, LED_OFF)
check_b = Program().when_digital(BUTTON_B, PRESSED, then=on, otherwise=off)

flow = Program()
flow.digital.set(BUTTON_A, BUTTON_MODE)
flow.digital.set(BUTTON_B, BUTTON_MODE)
flow.digital.set(LED_PIN, "output")
flow.when_digital(BUTTON_A, PRESSED, then=check_b, otherwise=off)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
