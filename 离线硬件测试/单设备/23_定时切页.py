"""时间到就切页，两个页面共用一个后台整数。

SPI 屏按顶部 GPIO 表接线、供电并共地。重启后每三秒切页，计数应跨页连续。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
FIRST_TITLE, SECOND_TITLE = "页面一", "页面二"
FIRST_BG, SECOND_BG = "black", "blue"
PAGE_SECONDS = 3
COUNT_SECONDS, COUNT_STEP = 1, 1
AUTOSTART = True


def first_page(page):
    page.display.fill(FIRST_BG)
    page.display.text(FIRST_TITLE, x=8, y=8)
    page.display.value("count", x=8, y=34, width=112, height=22, background=FIRST_BG)


def second_page(page):
    page.display.fill(SECOND_BG)
    page.display.text(SECOND_TITLE, x=8, y=8)
    page.display.value("count", x=8, y=34, width=112, height=22, background=SECOND_BG)


flow = Program()
flow.display.set(**TFT)
flow.variables.integer("count", start=0, step=COUNT_STEP, interval=COUNT_SECONDS)
flow.pages.define("first", first_page)
flow.pages.define("second", second_page)
flow.pages.show("first")
flow.wait(PAGE_SECONDS)
flow.pages.show("second")
flow.wait(PAGE_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
