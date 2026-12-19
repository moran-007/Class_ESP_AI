"""电位器选舵机的三个位置。

电位器两端接 3.3V 和 GND，中间脚接 GPIO1。GPIO14 只接舵机信号。
拆下连杆，舵机按规格供电并与板子共地。重启后转旋钮，角度应分三档变化。
"""

from ai_robot import Program, Robot

PORT = "COM5"
ADC_PIN, SERVO_PIN = 1, 14
LOW_LIMIT, HIGH_LIMIT = 1250, 2800
LOW_ANGLE, MID_ANGLE, HIGH_ANGLE = 60, 90, 120
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
POLL_SECONDS = 0.2
AUTOSTART = True

mid_or_high = Program().when_analog(
    ADC_PIN, "<", HIGH_LIMIT,
    then=Program().servo.move("arm", MID_ANGLE),
    otherwise=Program().servo.move("arm", HIGH_ANGLE),
)
flow = Program()
flow.analog.set(ADC_PIN)
flow.servo.set(SERVO_PIN, name="arm", min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
               min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
flow.when_analog(
    ADC_PIN, "<", LOW_LIMIT,
    then=Program().servo.move("arm", LOW_ANGLE),
    otherwise=mid_or_high,
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
