"""用按钮切换 SPI 屏上的底色、中文和基本图形。

按顶部 GPIO 表接 TFT，TFT 按模组规格供电并共地。GPIO2 经按钮接 GND。
保存并重启后，按下显示蓝底实心框，松开回到黑底线框。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
BUTTON_PIN, BUTTON_MODE, PRESSED = 2, "input_pullup", 0
DOWN_TEXT, UP_TEXT = "按钮按下", "按钮松开"
DOWN_BACKGROUND, UP_BACKGROUND = "blue", "black"
POLL_SECONDS = 0.1
AUTOSTART = True


def down_page(page):
    page.display.fill(DOWN_BACKGROUND)
    page.display.text(DOWN_TEXT, x=8, y=8)
    page.display.rect(8, 35, 80, 28, color="yellow", filled=True)


def up_page(page):
    page.display.fill(UP_BACKGROUND)
    page.display.text(UP_TEXT, x=8, y=8)
    page.display.rect(8, 35, 80, 28, color="cyan")
    page.display.line(8, 35, 87, 62, color="cyan")


flow = Program()
flow.display.set(**TFT)
flow.digital.set(BUTTON_PIN, BUTTON_MODE)
flow.pages.define("down", down_page)
flow.pages.define("up", up_page)
flow.when_digital(
    BUTTON_PIN, PRESSED,
    then=Program().pages.show("down"),
    otherwise=Program().pages.show("up"),
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
