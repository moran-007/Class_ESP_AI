"""接好 SPI 屏幕。开发板须已保存 Wi-Fi、可达的局域网 NTP 和时区。
上电后显示时钟页。校时前显示占位，收到有效时间后应看到当地时间和走秒。
"""

from ai_robot import Program, Robot

PORT = "COM5"
PANEL, ROTATION = "st7789_240x320", 1
SCK, MOSI, CS, DC, RST, BLK = 4, 5, 15, 7, 6, -1
TITLE = "单板网络时钟"
CLOCK_FORMAT = "time"
SYNC_TIMEOUT = 30
RESULT_SECONDS = 10

flow = Program()
flow.display.set(panel=PANEL, sck=SCK, mosi=MOSI, cs=CS, dc=DC, rst=RST,
                 backlight=BLK, rotation=ROTATION)


def draw_clock(page):
    page.display.fill("black")
    page.display.text(TITLE, x=8, y=8, color="cyan")
    page.display.clock(x=8, y=35, width=100, height=32, format=CLOCK_FORMAT)


flow.pages.define(1, draw_clock)
flow.pages.show(1)
flow.test.network("clock", timeout=SYNC_TIMEOUT)
flow.wait(RESULT_SECONDS)
flow.led.off()  # 熄灭校时结果灯，时钟页继续走时。

with Robot(port=PORT) as robot:
    status = robot.clock.status()
    if not status["saved"] or not status["enabled"]:
        raise SystemExit("请先为本板保存并启用局域网校时。")
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
