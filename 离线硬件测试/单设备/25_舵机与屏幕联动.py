"""按按钮切换舵机目标角和屏幕文字。

GPIO2 经按钮接 GND。GPIO14 接舵机信号，舵机按规格供电并与板子共地，先卸下连杆。
SPI 屏按顶部 GPIO 表接线。重启即动作，按下和松开时分别核对舵机姿态及屏幕显示的目标。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
BUTTON_PIN, SERVO_PIN = 2, 14
BUTTON_MODE, PRESSED = "input_pullup", 0
DOWN_ANGLE, UP_ANGLE = 120, 60
MIN_ANGLE, MAX_ANGLE = 30, 150
MIN_PULSE_US, MAX_PULSE_US = 1000, 2000
TITLE = "舵机目标角"
POLL_SECONDS = 0.12
AUTOSTART = True


def draw_angle(page, angle):
    page.display.fill("black")
    page.display.text(TITLE, x=8, y=8, color="cyan")
    page.display.text(f"{angle} 度", x=8, y=34)


down = Program().servo.move("arm", DOWN_ANGLE)
down.pages.show("down")
up = Program().servo.move("arm", UP_ANGLE)
up.pages.show("up")

flow = Program()
flow.display.set(**TFT)
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.servo.set(SERVO_PIN, name="arm", min_angle=MIN_ANGLE, max_angle=MAX_ANGLE,
               min_pulse_us=MIN_PULSE_US, max_pulse_us=MAX_PULSE_US)
flow.pages.define("down", lambda page: draw_angle(page, DOWN_ANGLE))
flow.pages.define("up", lambda page: draw_angle(page, UP_ANGLE))
flow.when_digital(BUTTON_PIN, PRESSED, then=down, otherwise=up)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
