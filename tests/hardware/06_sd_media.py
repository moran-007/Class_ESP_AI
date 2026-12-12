"""显式写入SD新测试目录、完整读回并显示图文；不覆盖旧文件、不发声或做GPIO复用实验。"""
import argparse
import json
import sys

from ai_robot import Robot
from ai_robot.sd_media import run_media_test

# 当前参考PCB：请按实际板线路填写；软件配置不会搬移已经焊好的铜线。
SD_CLK, SD_CMD, SD_D0, SD_D1, SD_D2, SD_D3, SD_CD = 1, 8, 13, 2, 9, 12, 5
SD_FREQUENCY_KHZ = 20000
TFT_SCLK, TFT_MOSI, TFT_CS, TFT_DC, TFT_RST, TFT_BL = 10, 11, 14, 21, 7, 6


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--run', action='store_true', help='连接指定设备、写新目录并显示SD读回图文')
    args = parser.parse_args()
    if not args.run:
        print('未连接设备。添加--run执行SD写卡与显示测试；旧文件不覆盖，测试资产保留。')
        print('SD: CLK1 CMD8 D0=13 D1=2 D2=9 D3=12 CD5；TFT: SCLK10 MOSI11 CS14 DC21 RST7 BL6。')
        return 0
    try:
        with Robot(port=args.port, timeout=15.0) as robot:
            report = run_media_test(
                robot,
                sd_pins=dict(clk=SD_CLK, cmd=SD_CMD, d0=SD_D0, d1=SD_D1, d2=SD_D2,
                             d3=SD_D3, cd=SD_CD, frequency_khz=SD_FREQUENCY_KHZ),
                display_pins=dict(panel='st7789_240x320', sck=TFT_SCLK, mosi=TFT_MOSI,
                                  cs=TFT_CS, dc=TFT_DC, rst=TFT_RST, backlight=TFT_BL,
                                  rotation=1, invert=True, brightness=60),
                hold_seconds=3)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report['passed'] else 1
    except Exception as error:
        print(f'SD图文测试未通过：{type(error).__name__}: {error}', file=sys.stderr)
        for note in getattr(error, '__notes__', ()):
            print(note, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
