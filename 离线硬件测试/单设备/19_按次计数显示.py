"""一个按钮计数，另一按钮清零。

GPIO2 和 GPIO18 分别经按钮接 GND。SPI 屏按顶部 GPIO 表接线、供电并共地。
重启后计数从零开始，按住计数按钮只加一次，松开再按可继续加。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
COUNT_PIN, RESET_PIN = 2, 18
BUTTON_MODE, PRESSED = "input_pullup", 0
TITLE = "按键计数"
START_COUNT, INCREMENT = 0, 1
POLL_SECONDS = 0.08
AUTOSTART = True


def count_page(page):
    page.display.fill("black")
    page.display.text(TITLE, x=8, y=8, color="cyan")
    page.display.value("count", x=8, y=32, width=112, height=20)


add_once = Program()
add_once.variables.add("count", INCREMENT)
add_once.variables.set("held", 1)
down = Program().when_variable("held", "==", 0, then=add_once)
released = Program().variables.set("held", 0)

flow = Program()
flow.display.set(**TFT)
flow.variables.integer("count", start=START_COUNT)
flow.variables.integer("held", start=0)
flow.digital.set(COUNT_PIN, BUTTON_MODE)
flow.digital.set(RESET_PIN, BUTTON_MODE)
flow.pages.define("count", count_page)
flow.pages.show("count")
flow.when_digital(COUNT_PIN, PRESSED, then=down, otherwise=released)
flow.when_digital(RESET_PIN, PRESSED, then=Program().variables.set("count", START_COUNT))
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
