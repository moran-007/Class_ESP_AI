"""按钮改变屏幕背光亮度。

需要可由 GPIO 驱动的独立 BLK 脚，默认接 GPIO16。屏幕按规格供电并共地。
GPIO2 经按钮接 GND。保存并重启后，按下变亮，松开变暗。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=16, rotation=1)
BUTTON_PIN, BUTTON_MODE, PRESSED = 2, "input_pullup", 0
TITLE = "屏幕背光测试"
BRIGHT_LEVEL, DIM_LEVEL = 85, 20  # 背光 0～100。
POLL_SECONDS = 0.1
AUTOSTART = True


def backlight_page(page):
    page.display.fill("white")
    page.display.text(TITLE, x=8, y=8, color="black")


flow = Program()
flow.display.set(**TFT, brightness=DIM_LEVEL)
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.pages.define("backlight", backlight_page)
flow.pages.show("backlight")
flow.when_digital(
    BUTTON_PIN, PRESSED,
    then=Program().display.brightness(BRIGHT_LEVEL),
    otherwise=Program().display.brightness(DIM_LEVEL),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
