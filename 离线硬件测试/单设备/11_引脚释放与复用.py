"""同一 GPIO 先输出数字高电平，再释放并改为 PWM。

GPIO17 经 330 Ω 电阻接 LED，负极接 GND。保存并重启后应循环全亮、变暗、熄灭。
"""

from ai_robot import Program, Robot

PORT = "COM5"
LED_PIN = 17
ON_LEVEL = 1
DIM_DUTY, OFF_DUTY = 20, 0
HOLD_SECONDS = 0.8
AUTOSTART = True

flow = Program()
flow.digital.set(LED_PIN, "output")
flow.digital.write(LED_PIN, ON_LEVEL)
flow.wait(HOLD_SECONDS)
flow.digital.release(LED_PIN)

flow.pwm.set(LED_PIN)
flow.pwm.write(LED_PIN, DIM_DUTY)
flow.wait(HOLD_SECONDS)
flow.pwm.write(LED_PIN, OFF_DUTY)
flow.wait(HOLD_SECONDS)
flow.digital.release(LED_PIN)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
