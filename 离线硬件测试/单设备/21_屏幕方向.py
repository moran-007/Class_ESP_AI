"""用角落标记检查屏幕旋转和裁边。

SPI 屏按顶部 GPIO 表接线、供电并共地。修改 rotation（0～3）、保存并重启。
应看到左上红、右上绿、左下蓝、右下黄四个色块和中间的方向编号。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
MARK_SIZE = 12
TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT = "red", "green", "blue", "yellow"
AUTOSTART = True

width, height = {
    "st7735s_128x160": (128, 160),
    "st7789_240x240": (240, 240),
    "st7789_240x320": (240, 320),
}[TFT["panel"]]
if TFT["rotation"] % 2:
    width, height = height, width


def orientation_page(page):
    page.display.fill("black")
    page.display.rect(0, 0, MARK_SIZE, MARK_SIZE, color=TOP_LEFT, filled=True)
    page.display.rect(width - MARK_SIZE, 0, MARK_SIZE, MARK_SIZE, color=TOP_RIGHT, filled=True)
    page.display.rect(0, height - MARK_SIZE, MARK_SIZE, MARK_SIZE, color=BOTTOM_LEFT, filled=True)
    page.display.rect(width - MARK_SIZE, height - MARK_SIZE, MARK_SIZE, MARK_SIZE,
                      color=BOTTOM_RIGHT, filled=True)
    page.display.text(f"旋转 {TFT['rotation']}", x=width // 3, y=height // 2)


flow = Program()
flow.display.set(**TFT)
flow.pages.define("orientation", orientation_page)
flow.pages.show("orientation")

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=False, autostart=AUTOSTART))
