"""已配置 CAM 镜头和同板 SPI 屏幕。依照板型核对以下 GPIO，无独立背光线时
保持 BLK=-1。上电后在屏幕上看 RGB565 单帧，移动镜头再上电比较构图。
"""

from ai_robot import Program, Robot

PORT = "COM5"
PANEL, ROTATION = "st7789_240x320", 1
# 这组接线避开 N16R8 CAM 自带相机与卡槽用脚。外接镜头用户请重新核对。
SCK, MOSI, CS, DC, RST, BLK = 14, 21, 47, 41, 42, -1
SHOW_SECONDS = 10

flow = Program()
flow.display.set(panel=PANEL, sck=SCK, mosi=MOSI, cs=CS, dc=DC, rst=RST,
                 backlight=BLK, rotation=ROTATION)
flow.test.camera(format="rgb565", show=True)
flow.wait(SHOW_SECONDS)

with Robot(port=PORT) as robot:
    # 会替换板上原有的固化 Program，保存后重新上电观察。
    print(robot.program.save(flow, autostart=True))
