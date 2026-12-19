"""按钮作使能，电位器选择亮度，同一块板输出 GPIO、PWM 和 RGB。

GPIO2 经按钮接 GND。电位器两端接 3.3V 和 GND，中间脚接 GPIO1。
GPIO12、GPIO17 各经 330 Ω 电阻接一只 LED，负极共地。
重启后松开全灭，按住按钮点亮 GPIO12 和板载灯，转动电位器检查 GPIO17 的两档亮度。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN, ADC_PIN, LED_PIN, PWM_PIN = 2, 1, 12, 17
BUTTON_MODE, PRESSED = "input_pullup", 0
LED_ON, LED_OFF = 1, 0
THRESHOLD = 2000
LOW_DUTY, HIGH_DUTY, OFF_DUTY = 20, 85, 0
ENABLED_COLOR, BRIGHTNESS = "green", 8
POLL_SECONDS = 0.1
AUTOSTART = True

enabled = Program()
enabled.digital.write(LED_PIN, LED_ON)
enabled.led.color(ENABLED_COLOR, brightness=BRIGHTNESS)
enabled.when_analog(
    ADC_PIN, ">=", THRESHOLD,
    then=Program().pwm.write(PWM_PIN, HIGH_DUTY),
    otherwise=Program().pwm.write(PWM_PIN, LOW_DUTY),
)
disabled = Program()
disabled.digital.write(LED_PIN, LED_OFF)
disabled.pwm.write(PWM_PIN, OFF_DUTY)
disabled.led.off()

flow = Program()
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.analog.set(ADC_PIN)
flow.digital.set(LED_PIN, "output")
flow.pwm.set(PWM_PIN)
flow.when_digital(BUTTON_PIN, PRESSED, then=enabled, otherwise=disabled)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
