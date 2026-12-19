"""按钮在两个目标角之间切换。

GPIO2 经按钮接 GND，GPIO14 接舵机信号线。拆下连杆，按舵机规格供电，并与板子共地。
保存并重启即会动作。按下转到 120°，松开转到 60°。
"""

from ai_robot import Program, Robot

PORT = "COM5"
BUTTON_PIN, SERVO_PIN = 2, 14
BUTTON_MODE, PRESSED = "input_pullup", 0
DOWN_ANGLE, UP_ANGLE = 120, 60
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
POLL_SECONDS = 0.15
AUTOSTART = True

flow = Program()
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.servo.set(SERVO_PIN, name="arm", min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
               min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
flow.when_digital(
    BUTTON_PIN, PRESSED,
    then=Program().servo.move("arm", DOWN_ANGLE),
    otherwise=Program().servo.move("arm", UP_ANGLE),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
