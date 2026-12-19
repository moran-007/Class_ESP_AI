"""旋钮控制屏幕上的三档条形图。

电位器两端接 3.3V 和 GND，中间脚接 GPIO1。SPI 屏按顶部 GPIO 表接线、供电并共地。
重启后转动旋钮，观察条形长短和颜色随 ADC 档位变化。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
ADC_PIN = 1
LOW_LIMIT, HIGH_LIMIT = 1250, 2800
TITLE, TRACK_WIDTH = "模拟输入档位", 110
LOW_BAR, MID_BAR, HIGH_BAR = 25, 60, 105
LOW_COLOR, MID_COLOR, HIGH_COLOR = "red", "yellow", "green"
POLL_SECONDS = 0.12
AUTOSTART = True


def draw_bar(page, length, color):
    page.display.fill("black")
    page.display.text(TITLE, x=8, y=8)
    page.display.rect(8, 34, TRACK_WIDTH, 20)
    page.display.rect(10, 36, length, 16, color=color, filled=True)


mid_or_high = Program().when_analog(
    ADC_PIN, "<", HIGH_LIMIT,
    then=Program().pages.show("mid"),
    otherwise=Program().pages.show("high"),
)
flow = Program()
flow.display.set(**TFT)
flow.analog.set(ADC_PIN)
flow.pages.define("low", lambda page: draw_bar(page, LOW_BAR, LOW_COLOR))
flow.pages.define("mid", lambda page: draw_bar(page, MID_BAR, MID_COLOR))
flow.pages.define("high", lambda page: draw_bar(page, HIGH_BAR, HIGH_COLOR))
flow.when_analog(
    ADC_PIN, "<", LOW_LIMIT,
    then=Program().pages.show("low"),
    otherwise=mid_or_high,
)
flow.wait(POLL_SECONDS)

with Robot(port=PORT) as robot:
    # 保存会替换板上唯一的 Program。退出后重新上电观察。
    print(robot.program.save(flow, loop=True, autostart=AUTOSTART))
