"""运行会写入SD新测试目录并更新屏幕；不覆盖旧文件、不发声，不做引脚复用实验。"""
import json

from ai_robot import Robot
from ai_robot.sd_media import run_media_test

PORT = "COM12"
# 当前PCB：4位SDMMC。以下为GPIO号，不是排针位置；不同PCB须按实际原理图填写。
SD_CLK, SD_CMD, SD_D0, SD_D1, SD_D2, SD_D3, SD_CD = 1, 8, 13, 2, 9, 12, 5
SD_FREQUENCY_KHZ = 20000
# 当前PCB屏幕：ST7789 240x320，rotation1后320x240；与SD没有共用GPIO。
TFT_SCLK, TFT_MOSI, TFT_CS, TFT_DC, TFT_RST, TFT_BL = 10, 11, 14, 21, 7, 6


def main():
    with Robot(port=PORT, timeout=15.0) as robot:
        report = run_media_test(
            robot,
            sd_pins=dict(clk=SD_CLK, cmd=SD_CMD, d0=SD_D0, d1=SD_D1, d2=SD_D2,
                         d3=SD_D3, cd=SD_CD, frequency_khz=SD_FREQUENCY_KHZ),
            display_pins=dict(panel='st7789_240x320', sck=TFT_SCLK, mosi=TFT_MOSI,
                              cs=TFT_CS, dc=TFT_DC, rst=TFT_RST, backlight=TFT_BL,
                              rotation=1, invert=True, brightness=60),
            hold_seconds=3)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    print('图片、文字和WAV已留在新测试目录。显示链路为SD→USB→电脑解码→USB→屏幕；未脱机播放音频。')
    print('自动检查通过不等于屏幕实物验收，physical_verified仍为False。')


if __name__ == '__main__':
    main()
