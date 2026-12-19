"""测试舵机定位后停止控制脉冲。

GPIO14 只接舵机信号，舵机按规格供电并与板子共地。先卸下连杆。
重启后亮绿灯并转至中位，等待后停止控制脉冲并亮黄灯，最终熄灯。
释放信号后舵机仍有供电，保持力由具体型号决定。
"""

from ai_robot import Program, Robot

PORT = "COM5"
SERVO_PIN = 14
TARGET_ANGLE = 90
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
MOVE_COLOR, RELEASE_COLOR = "green", "yellow"
BRIGHTNESS = 8
MOVE_SECONDS, RELEASE_SECONDS = 2, 2
AUTOSTART = True

flow = Program()
flow.servo.set(SERVO_PIN, name="arm", min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
               min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
flow.led.color(MOVE_COLOR, brightness=BRIGHTNESS)
flow.servo.move("arm", TARGET_ANGLE)
flow.wait(MOVE_SECONDS)
flow.servo.release("arm")
flow.led.color(RELEASE_COLOR, brightness=BRIGHTNESS)
flow.wait(RELEASE_SECONDS)
flow.led.off()

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=False, autostart=AUTOSTART))
