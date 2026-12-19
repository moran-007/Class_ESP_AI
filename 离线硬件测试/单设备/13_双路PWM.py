"""按按钮交换两路 PWM 的亮暗。

GPIO2 经按钮接 GND。GPIO17 和 GPIO18 各经独立 330 Ω 电阻接一只 LED，两个负极接 GND。
保存并重启后，按下时第一个亮，松开时第二个亮。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN, PWM_A, PWM_B = 2, 17, 18
BUTTON_MODE, PRESSED = "input_pullup", 0
BRIGHT_DUTY, DIM_DUTY = 80, 12
POLL_SECONDS = 0.1
AUTOSTART = True

down = Program()
down.pwm.write(PWM_A, BRIGHT_DUTY)
down.pwm.write(PWM_B, DIM_DUTY)
up = Program()
up.pwm.write(PWM_A, DIM_DUTY)
up.pwm.write(PWM_B, BRIGHT_DUTY)

flow = Program()
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.pwm.set(PWM_A)
flow.pwm.set(PWM_B)
flow.when_digital(BUTTON_PIN, PRESSED, then=down, otherwise=up)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
