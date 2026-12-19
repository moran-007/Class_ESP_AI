"""板端定时计数，每秒加一。

SPI 屏按顶部 GPIO 表接线、供电并共地。画面宽度要容纳数字区域，区域至少宽 133 像素。
保存并重启后计数一直增加。再次断电上电，数字回到起始值。
"""

from ai_robot import Program, Robot

PORT = "COM5"
TFT = dict(panel="st7789_240x320", sck=4, mosi=5, cs=15, dc=7, rst=6,
           backlight=-1, rotation=1)
TITLE = "开机计时"
START, STEP, INTERVAL_SECONDS = 0, 1, 1
COUNT_BOX = dict(x=8, y=36, width=144, height=20)
AUTOSTART = True

flow = Program()
flow.display.set(**TFT)
flow.display.fill("black")
flow.display.text(TITLE, x=8, y=8, color="cyan")
flow.display.counter(start=START, step=STEP, interval=INTERVAL_SECONDS, **COUNT_BOX)

with Robot(port=PORT) as robot:
    # 计数指令会自行持续运行。保存会替换板上唯一的 Program。
    print(robot.program.save(flow, loop=False, autostart=AUTOSTART))
