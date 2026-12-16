"""配置接收端 ESP32，从同一 Wi-Fi 的 CAM 板直接取图并显示。"""

import argparse
import json
import sys
from time import monotonic, sleep

from ai_robot import Robot, RobotError


def show_status(port, seconds):
    with Robot(port=port, read_only=True) as board:
        started = monotonic()
        initial = status = board.camera.display_status()
        while monotonic() - started < seconds:
            sleep(min(1, max(0, seconds - (monotonic() - started))))
            status = board.camera.display_status()
        result = dict(status)
        delta = status["drawn"] - initial["drawn"]
        if seconds and delta >= 0:
            elapsed = monotonic() - started
            result["sample_drawn_fps"] = round(delta / elapsed, 2)
            result["sample_received_fps"] = round((status["received"] - initial["received"]) / elapsed, 2)
            if delta and "draw_total_ms" in initial:
                result["sample_mean_draw_ms"] = round((status["draw_total_ms"] - initial["draw_total_ms"]) / delta, 2)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if not seconds or delta > 0 else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="屏幕板的 USB 串口")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--camera-ip", help="CAM 板的局域网 IPv4 地址")
    action.add_argument("--off", action="store_true", help="关闭接收")
    action.add_argument("--benchmark", action="store_true", help="测量本地全屏 RGB565 写入速度")
    parser.add_argument("--spi-mhz", type=int, choices=(8, 12, 15), help="投屏 SPI 请求时钟，单位为 MHz。测速时只测指定档位")
    parser.add_argument("--format", choices=("jpeg", "rgb565"), default="jpeg")
    parser.add_argument("--mirror-x", action=argparse.BooleanOptionalAction, default=None,
                        help="切换画面左右镜像，默认沿用保存值")
    parser.add_argument("--watch", type=int, default=0, metavar="SECONDS", help="测量这段时间内的刷屏速率")
    args = parser.parse_args()
    if not 0 <= args.watch <= 120:
        parser.error("--watch 须在 0～120 秒之间")
    if args.off and args.watch:
        parser.error("--off 无需测量刷屏帧率")
    if args.mirror_x is not None and not args.camera_ip:
        parser.error("调整镜像时需要填写 --camera-ip")

    if args.benchmark and args.watch:
        parser.error("--benchmark 单独测量本地写屏")

    try:
        if args.benchmark:
            with Robot(port=args.port, timeout=5) as board:
                board.display.begin()
                clocks = (args.spi_mhz * 1_000_000,) if args.spi_mhz else (8_000_000, 12_000_000)
                for spi_hz in clocks:
                    result = board.display.benchmark_spi(spi_hz)
                    result["local_write_fps"] = round(result["frames"] * 1_000_000 / result["write_us"], 2)
                    print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.camera_ip or args.off or args.spi_mhz is not None:
            with Robot(port=args.port) as board:
                host, frame_format = args.camera_ip, args.format
                if host is None and not args.off:
                    saved = board.camera.display_status()
                    host, frame_format = saved["host"] or None, saved["format"]
                spi_hz = None if args.spi_mhz is None else args.spi_mhz * 1_000_000
                board.camera.configure_display(host=host, format=frame_format, mirror_x=args.mirror_x, spi_hz=spi_hz)
        return show_status(args.port, args.watch)
    except (RobotError, ValueError, OSError) as error:
        print(f"屏幕联动失败，{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
