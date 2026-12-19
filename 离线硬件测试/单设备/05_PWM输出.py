"""电位器控制 PWM 三档亮度。

电位器两端接 3.3V 和 GND，中间脚接 GPIO1。GPIO17 经 330 Ω 电阻接 LED，负极接 GND。
固化后转动旋钮，亮度应依次经过低、中、高三档。
"""

from ai_robot import Program, Robot

PORT = "COM5"
ADC_PIN, PWM_PIN = 1, 17
LOW_LIMIT, HIGH_LIMIT = 1250, 2800
LOW_DUTY, MID_DUTY, HIGH_DUTY = 10, 45, 90  # 占空比 0～100。
POLL_SECONDS = 0.12
AUTOSTART = True

mid_or_high = Program()
mid_or_high.when_analog(
    ADC_PIN, "<", HIGH_LIMIT,
    then=Program().pwm.write(PWM_PIN, MID_DUTY),
    otherwise=Program().pwm.write(PWM_PIN, HIGH_DUTY),
)
flow = Program()
flow.analog.set(ADC_PIN)
flow.pwm.set(PWM_PIN)
flow.when_analog(
    ADC_PIN, "<", LOW_LIMIT,
    then=Program().pwm.write(PWM_PIN, LOW_DUTY),
    otherwise=mid_or_high,
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
