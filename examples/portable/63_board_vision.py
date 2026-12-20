"""板载 CAM 画面由电脑识别，输出 JSON。指定 --screen-port 时接管并更新该屏幕。"""
import argparse
from contextlib import ExitStack
from ipaddress import IPv4Address
import json
from math import isfinite
from pathlib import Path
import sys
from time import monotonic, sleep

from ai_robot import BoardCameraFeed, BoardVision, ConnectionLostError, ProtocolError, Robot, RobotError


_LOST_AFTER = 1.5
_LIVE_RECONNECT_AFTER = 4.0
_MODE_FIELD = {"object": "object", "gesture": "pose", "pose": "pose", "color": "color"}
_FIELD_TITLE = {"object": "物体", "gesture": "手势", "pose": "朝向", "color": "颜色"}


def result_rows(result, mode, width):
    if result is None:
        lines = ("等待相机画面", "")
    elif result["status"] in ("offline", "stale"):
        lines = ("相机数据暂不可用", "")
    else:
        selected = result[_MODE_FIELD[mode]]
        title = _FIELD_TITLE[mode]
        first = f"{title} {selected['name'] if selected else '--'}"
        color = result["color"]
        second = f"颜色 {color['name'] if color else '--'}" if mode != "color" else ""
        lines = (first, second)
    limit = min((width - 12) // 12, 32)
    rows = []
    for line in lines:
        rendered = line.encode("gb2312", errors="replace").decode("gb2312")
        if len(rendered) > limit:
            rendered = rendered[:limit - 1] + "."
        rows.append(rendered)
    return tuple(rows)


class ResultScreen:
    def __init__(self, display, mode):
        self.display = display
        self.mode = mode
        self.width = display.begin()["width"]
        self.rows = ("", "")

    def show(self, result):
        rows = result_rows(result, self.mode, self.width)
        for index, rendered in enumerate(rows):
            old, y = self.rows[index], 8 + index * 18
            if rendered != old:
                if old:
                    self.display.rect(6, y, self.width - 12, 16, color="black", filled=True)
                if rendered:
                    self.display.text(rendered, x=6, y=y)
        self.rows = rows


class LiveResultScreen:
    def __init__(self, camera, host, mode):
        self.camera = camera
        self.mode = mode
        self.width = camera.begin_live_display(host)["width"]
        self.rows = None
        self.next_update = 0

    def show(self, result):
        if result is not None and result["status"] in ("offline", "stale"):
            rows = ("识别重连中", "")
        else:
            rows = result_rows(result, self.mode, self.width)
        if rows != self.rows or monotonic() >= self.next_update:
            self.camera.display_overlay(*rows)
            self.rows = rows
            self.next_update = monotonic() + 0.75


def _emit(result):
    print(json.dumps(result, separators=(",", ":"), allow_nan=False), flush=True)


def run(feed, vision, screen, *, result_timeout=None, live_screen=False):
    once = result_timeout is not None
    last_frame_at = monotonic()
    lost_after = _LIVE_RECONNECT_AFTER if live_screen else _LOST_AFTER
    deadline = last_frame_at + result_timeout if once else float("inf")
    last_result = None
    reported_error = None
    while (remaining := deadline - monotonic()) > 0:
        try:
            frame = feed.read(timeout=min(0.25, remaining))
        except (ConnectionLostError, ProtocolError) as error:
            detail = str(error)
            if detail != reported_error:
                print(f"CAM 取帧失败，{detail}。正在重试。", file=sys.stderr, flush=True)
                reported_error = detail
            result = vision.unavailable(feed.source, "camera_error")
        else:
            if frame is not None:
                reported_error = None
                result = vision.recognize(frame)
                if not live_screen or result["status"] != "stale":
                    last_frame_at = monotonic()
            elif monotonic() - last_frame_at >= lost_after:
                if last_result is not None and last_result["status"] == "offline":
                    if live_screen and screen is not None:
                        screen.show(last_result)
                    continue
                result = vision.unavailable(feed.source, "camera_error" if reported_error else "no_recent_frame")
            else:
                continue
        if live_screen and result["status"] in ("offline", "stale"):
            if monotonic() - last_frame_at < lost_after:
                continue
            if result["status"] == "stale":
                result = vision.unavailable(feed.source, "stale_frame")
        if screen is not None:
            screen.show(result)
        if once and result[_MODE_FIELD[vision.mode]] is not None:
            _emit(result)
            if screen is not None:
                sleep(_LOST_AFTER)
            return 0
        if not once and (result != last_result or result["frame_id"] is not None):
            _emit(result)
        last_result = result
    if last_result is None or monotonic() - last_frame_at >= lost_after:
        last_result = vision.unavailable(feed.source, "result_timeout")
    _emit(last_result)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera-ip", type=IPv4Address, required=True, help="CAM 板的局域网 IPv4")
    parser.add_argument("--format", choices=("auto", "jpeg", "rgb565"), default="auto", help="相机帧格式")
    parser.add_argument("--screen-port", help="另一块屏幕板的 USB 串口，例如 COM4。省略时只输出 JSON")
    parser.add_argument("--live-screen", action="store_true", help="在屏幕板显示实时 JPEG 与下方识别文字")
    parser.add_argument("--mode", choices=tuple(_MODE_FIELD), default="object", help="物体类别、手势、离散朝向或仅颜色")
    parser.add_argument("--image-model", type=Path, help="课堂 NPZ 模型，pose 模式必填")
    parser.add_argument("--model-dir", type=Path, help="可选，指定现有 SDK 预训练模型目录")
    parser.add_argument("--min-score", type=float, default=0.65, help="模型分值门槛")
    parser.add_argument("--stable-frames", type=int, default=3, help="确认类别所需的连续不同帧数")
    parser.add_argument("--white-balance", type=float, nargs=3, default=(1, 1, 1), metavar=("R", "G", "B"),
                        help="解码后的 RGB 增益，默认 1 1 1")
    parser.add_argument("--once", action="store_true", help="只返回本模式的一个结果。默认持续输出")
    parser.add_argument("--result-timeout", type=float, default=12.0, help="单次模式等待结果的秒数，默认 12")
    args = parser.parse_args(argv)
    if not isfinite(args.result_timeout) or args.result_timeout <= 0:
        parser.error("--result-timeout 须为正的有限秒数")
    if args.screen_port is not None and args.screen_port.strip().upper() in ("", "AUTO"):
        parser.error("--screen-port 须明确指定屏幕板串口")
    if args.live_screen and (not args.screen_port or args.format == "rgb565"):
        parser.error("--live-screen 需要 --screen-port 和原生 JPEG 相机")
    try:
        feed = BoardCameraFeed(args.camera_ip, format="jpeg" if args.live_screen else args.format,
                               white_balance=args.white_balance)
        with ExitStack() as stack:
            vision = stack.enter_context(BoardVision(
                mode=args.mode, image_model=args.image_model, model_dir=args.model_dir,
                min_score=args.min_score, stable_frames=args.stable_frames,
            ))
            screen = None
            if args.screen_port:
                robot = stack.enter_context(Robot(port=args.screen_port, timeout=2))
                screen = (LiveResultScreen(robot.camera, str(args.camera_ip), args.mode) if args.live_screen
                          else ResultScreen(robot.display, args.mode))
                screen.show(None)
            stack.enter_context(feed)
            return run(feed, vision, screen, result_timeout=args.result_timeout if args.once else None,
                       live_screen=args.live_screen)
    except KeyboardInterrupt:
        return 130
    except (RobotError, OSError, ValueError, RuntimeError) as error:
        print(f"板载视觉运行失败，{error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
