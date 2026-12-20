"""Verify CAM → host results using loopback HTTP and the native screen core."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import runpy
from struct import pack
from threading import Event, Thread
from time import monotonic
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from zlib import crc32

from ai_robot import BoardCameraFeed, BoardVision, ConnectionLostError, Frame, Robot
from ai_robot.camera_feed import _CameraConnection
from test_native_integration import ProcessTransport


@contextmanager
def camera_server(reply, *, legacy_rgb565=False):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def handle(self):
            with suppress(ConnectionError):
                super().handle()

        def do_GET(self):
            if legacy_rgb565 and self.path.startswith("/stream?format=rgb565"):
                status, headers, body = 400, {}, b"Unsupported preview option"
            else:
                status, headers, body = reply(self.path)
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            if isinstance(body, bytes):
                self.send_header("Content-Length", str(len(body)))
            else:
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                if isinstance(body, bytes):
                    self.wfile.write(body)
                else:
                    for chunk in body:
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                        self.wfile.flush()
                    self.wfile.write(b"0\r\n\r\n")
            except OSError:
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        worker.start()
        try:
            def connect(host, port, timeout):
                return _CameraConnection(host, server.server_port, timeout=timeout)

            with patch("ai_robot.camera_feed._CameraConnection", side_effect=connect):
                yield
        finally:
            server.shutdown()
            worker.join()


def rgb565_reply(number, raw):
    return 200, {
        "Content-Type": "application/octet-stream", "X-Camera-Format": "rgb565",
        "X-Camera-Width": "160", "X-Camera-Height": "120", "X-Camera-Stride": "320",
        "X-Camera-Byte-Order": "big", "X-Camera-Frame": str(number),
        "X-Camera-Age-Ms": "20", "X-Camera-Sensor": "8517", "X-Camera-Crc32": str(crc32(raw)),
    }, raw


def jpeg_reply(chunks, *, live):
    headers = {
        "Content-Type": "application/octet-stream", "X-Camera-Format": "jpeg",
        "X-Camera-Width": "320", "X-Camera-Height": "240",
    }
    if live:
        headers["X-Camera-Stream"] = "latest-v1"
        headers["Connection"] = "close"
    return 200, headers, chunks


def jpeg_bytes():
    from PIL import Image

    with Image.new("RGB", (320, 240), (220, 10, 5)) as image, BytesIO() as buffer:
        image.save(buffer, format="JPEG")
        return buffer.getvalue()


class CameraFeedTests(TestCase):
    @skipUnless(importlib.util.find_spec("PIL"), "Pillow required for JPEG decode")
    def test_live_jpeg_crosses_http_chunks_and_only_latest_frame_is_delivered(self):
        jpeg, stop_stream = jpeg_bytes(), Event()

        def chunks():
            for sequence in (0xffffffff, 1, 2):
                record = pack("!III", len(jpeg), crc32(jpeg), sequence) + jpeg
                yield record[:7]
                yield record[7:]
            stop_stream.wait(3)

        with camera_server(lambda _: jpeg_reply(chunks(), live=True)):
            feed = BoardCameraFeed("127.0.0.1", timeout=.5)
            try:
                with feed:
                    with feed._changed:
                        self.assertTrue(feed._changed.wait_for(
                            lambda: feed._pending is not None and feed._pending.sequence == 2, timeout=2))
                    frame = feed.read()
                    self.assertEqual((frame.frame_id, frame.width, frame.height), ("2", 320, 240))
                    self.assertGreater(frame.pixels[0], 200)
                    self.assertIsNone(feed.read(timeout=.01))
                self.assertFalse(feed._worker.is_alive())
            finally:
                stop_stream.set()

    @skipUnless(importlib.util.find_spec("PIL"), "Pillow required for fixture JPEG")
    def test_jpeg_keeps_connection_across_a_short_network_stall(self):
        jpeg = jpeg_bytes()
        hold = Event()
        requests = []

        def reply(path):
            requests.append(path)

            def chunks():
                yield pack("!III", len(jpeg), crc32(jpeg), 1) + jpeg
                hold.wait(1.2)
                yield pack("!III", len(jpeg), crc32(jpeg), 2) + jpeg
                hold.wait(3)

            return jpeg_reply(chunks(), live=True)

        with camera_server(reply), BoardCameraFeed("127.0.0.1", format="jpeg") as feed:
            try:
                self.assertEqual(feed.read_jpeg(timeout=2), jpeg)
                self.assertEqual(feed.read_jpeg(timeout=2), jpeg)
                self.assertEqual(requests, ["/stream"])
            finally:
                hold.set()

    @skipUnless(importlib.util.find_spec("PIL"), "Pillow required for JPEG decode")
    def test_legacy_jpeg_preview_and_raw_sensor_fallbacks(self):
        jpeg = jpeg_bytes()
        paths = []

        def old_firmware(path):
            paths.append(path)
            if path == "/stream":
                return 404, {}, b"missing"
            return jpeg_reply((pack("!II", len(jpeg), crc32(jpeg)) + jpeg,), live=False)

        with camera_server(old_firmware), BoardCameraFeed("127.0.0.1", format="jpeg") as feed:
            self.assertEqual(feed.read_jpeg(timeout=2), jpeg)
        self.assertEqual(paths[:2], ["/stream", "/preview"])

        paths.clear()
        raw = b"\x07\xe0" * (160 * 120)

        def raw_sensor(path):
            paths.append(path)
            if path == "/stream":
                return 503, {}, b"CAMERA_FORMAT_UNSUPPORTED"
            if path.startswith("/stream?"):
                return 400, {}, b"Unsupported preview option"
            return rgb565_reply(len(paths), raw)

        with camera_server(raw_sensor), BoardCameraFeed("127.0.0.1") as feed:
            frame = feed.read(timeout=2)
            self.assertEqual((frame.width, frame.pixels[:3]), (160, b"\x00\xff\x00"))
        self.assertEqual(paths[:3], ["/stream", "/stream?format=rgb565&size=160x120", "/frame"])

    def test_native_rgb565_stream_reassembles_checked_frames_at_requested_size(self):
        stop_stream = Event()
        raw = b"\x00\x1f" * (320 * 240)
        requested = []

        def reply(path):
            requested.append(path)
            _, headers, _ = jpeg_reply((), live=True)
            headers.update({"X-Camera-Format": "rgb565", "X-Camera-Byte-Order": "big", "X-Camera-Stride": "640"})

            def chunks():
                record = pack("!III", len(raw), crc32(raw), 32) + raw
                yield record[:9]
                yield record[9:]
                stop_stream.wait(3)

            return 200, headers, chunks()

        with camera_server(reply), BoardCameraFeed("127.0.0.1", format="rgb565", rgb565_size="320x240") as feed:
            try:
                frame = feed.read(timeout=2)
                self.assertEqual((frame.frame_id, frame.width, frame.height, frame.pixels[:3]),
                                 ("32", 320, 240, b"\x00\x00\xff"))
                self.assertEqual(requested, ["/stream?format=rgb565&size=320x240"])
            finally:
                stop_stream.set()

    def test_stream_busy_does_not_switch_capture_format(self):
        for mode, path, error in (
                ("auto", "/stream", "CAMERA_STREAM_BUSY"),
                ("rgb565", "/stream?format=rgb565&size=160x120", "CAMERA_STREAM_FORMAT_BUSY")):
            with self.subTest(mode=mode):
                paths = []

                def busy(request_path):
                    paths.append(request_path)
                    return 503, {}, error.encode()

                with camera_server(busy), BoardCameraFeed("127.0.0.1", format=mode) as feed:
                    with self.assertRaisesRegex(ConnectionLostError, error):
                        feed.read(timeout=2)
                self.assertEqual(paths, [path])

    def test_bad_crc_is_rejected_then_capture_recovers(self):
        raw = b"\xf8\x00" * (160 * 120)
        number = 0

        def glitch(_):
            nonlocal number
            number += 1
            status, headers, body = rgb565_reply(number, raw)
            if number == 1:
                headers["X-Camera-Crc32"] = "0"
            return status, headers, body

        with camera_server(glitch, legacy_rgb565=True), BoardCameraFeed("127.0.0.1", format="rgb565") as feed:
            with self.assertRaisesRegex(ConnectionLostError, "CRC32"):
                feed.read(timeout=2)
            self.assertEqual(feed.read(timeout=2).pixels[:3], b"\xff\x00\x00")


@skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"), "vision dependencies")
class BoardVisionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        # Keep first-time OpenCV imports outside the live frame's freshness window.
        importlib.import_module("cv2")

    @staticmethod
    def example():
        return runpy.run_path(str(Path(__file__).resolve().parents[3] / "examples/portable/63_board_vision.py"))["main"]

    def test_color_stability_after_duplicate_blank_frame_and_disconnect(self):
        def frame(number, rgb, captured_at=None):
            arguments = {} if captured_at is None else {"captured_at": captured_at}
            return Frame(bytes(rgb) * 64, 8, 8, "rgb24", str(number), "board-camera:test", **arguments)

        with BoardVision(mode="color", stable_frames=2) as vision:
            original = frame(1, (255, 0, 28))  # HSV at the upper edge of red.
            self.assertEqual(vision.recognize(original)["status"], "waiting")
            self.assertEqual(vision.recognize(original)["reason"], "duplicate_frame")
            accepted = vision.recognize(frame(2, (255, 10, 0)))
            self.assertEqual(accepted["color"], {"label": "red", "name": "红色", "coverage": 1.0})
            self.assertEqual(vision.recognize(frame(3, (255, 255, 255)))["status"], "no_detection")
            self.assertEqual(vision.recognize(frame(4, (255, 0, 0)))["status"], "waiting")
            self.assertEqual(vision.unavailable(original.source)["status"], "offline")
            self.assertEqual(vision.recognize(frame(5, (255, 0, 0)))["status"], "waiting")
            self.assertEqual(vision.recognize(frame(6, (255, 0, 0), monotonic()-2))["status"], "stale")
            self.assertIsNone(vision.recognize(frame(7, (255, 0, 0)))["color"])

    @skipUnless(os.environ.get("AI_MAKER_NATIVE"), "native screen not configured")
    def test_portable_one_result_drives_saved_display_through_native_core(self):
        wire = ProcessTransport(os.environ["AI_MAKER_NATIVE"])
        self.addCleanup(wire.close)
        robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(robot.close)
        robot.display.configure(panel="st7789_240x320", rotation=3)
        wire_requests = []
        write = wire.write

        def trace(data):
            wire_requests.append(json.loads(data))
            return write(data)

        wire.write = trace
        raw = b"\xf8\x00" * (160 * 120)
        number = 0

        def reply(_):
            nonlocal number
            number += 1
            return rgb565_reply(number, raw)

        main = self.example()
        main.__globals__["Robot"] = lambda **_: robot
        main.__globals__["sleep"] = lambda _: None
        with camera_server(reply, legacy_rgb565=True), redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            self.assertEqual(main(["--camera-ip", "127.0.0.1", "--format", "rgb565",
                                   "--screen-port", "COM4", "--mode", "color", "--once"]), 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["color"]["label"], "red")
        self.assertEqual(result["source"], "board-camera:127.0.0.1")
        messages = [entry["args"]["text"] for entry in wire_requests if entry["op"] == "display.text"]
        self.assertEqual(messages, ["等待相机画面", "颜色 --", "颜色 红色"])
        self.assertEqual(wire_requests[-1]["op"], "session.close")

    def test_one_result_deadline_returns_machine_readable_offline_state(self):
        with (camera_server(lambda _: (503, {}, b"CAMERA_STREAM_BUSY")),
              redirect_stdout(StringIO()) as out, redirect_stderr(StringIO())):
            self.assertEqual(self.example()(["--camera-ip", "127.0.0.1", "--mode", "color",
                                             "--once", "--result-timeout", "0.25"]), 2)
        self.assertEqual(json.loads(out.getvalue())["status"], "offline")

    def test_continuous_screen_clears_the_previous_color_after_network_error(self):
        backend = self.example().__globals__
        display = Mock()
        display.begin.return_value = {"width": 320}
        screen = backend["ResultScreen"](display, "color")
        frame = Frame(b"\xff\x00\x00" * 64, 8, 8, "rgb24", "10", "board-camera:test")
        feed = Mock(source=frame.source)
        feed.read.side_effect = [frame, ConnectionLostError("disconnected"), KeyboardInterrupt()]
        with (BoardVision(mode="color", stable_frames=1) as vision,
              redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()),
              self.assertRaises(KeyboardInterrupt)):
            backend["run"](feed, vision, screen)
        observations = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([result["status"] for result in observations], ["ok", "offline"])
        self.assertIsNone(observations[-1]["color"])
        self.assertEqual(display.text.call_args_list[-1].args[0], "相机数据暂不可用")
        display.rect.assert_called_once_with(6, 8, 308, 16, color="black", filled=True)

    def test_live_screen_refreshes_unchanged_overlay_before_firmware_expires_it(self):
        backend = self.example().__globals__
        camera = Mock()
        camera.begin_live_display.return_value = {"width": 320}
        current = [42.0]
        with patch.dict(backend, {"monotonic": lambda: current[0]}):
            screen = backend["LiveResultScreen"](camera, "192.168.3.132", "gesture")
            result = {"status": "ok", "pose": {"name": "张开手掌"}, "color": {"name": "绿色"}}
            screen.show(result)
            screen.show(result)
            camera.display_overlay.assert_called_once_with("手势 张开手掌", "颜色 绿色")
            current[0] += .8
            screen.show(result)
        self.assertEqual(camera.display_overlay.call_count, 2)

    def test_live_screen_debounces_short_dropouts_but_reports_sustained_loss(self):
        backend = self.example().__globals__
        camera = Mock()
        camera.begin_live_display.return_value = {"width": 320}
        source = "board-camera:test"
        vision = Mock(mode="color")
        vision.recognize.side_effect = [
            {"frame_id": "1", "status": "ok", "color": {"name": "红色"}},
            {"frame_id": "2", "status": "stale", "color": None},
            {"frame_id": "3", "status": "ok", "color": {"name": "绿色"}},
            {"frame_id": "4", "status": "ok", "color": {"name": "蓝色"}},
        ]
        vision.unavailable.side_effect = lambda *_: {"frame_id": None, "status": "offline", "color": None}
        current = [0.]
        readings = iter([(0.0, object()), (1.1, ConnectionLostError("short stall")), (1.5, object()),
                         (2.2, object()), (6.1, None), (6.3, None), (7.4, None), (7.5, object())])

        def read_frame(**_):
            try:
                current[0], frame = next(readings)
            except StopIteration:
                raise KeyboardInterrupt from None
            if isinstance(frame, Exception):
                raise frame
            return frame

        feed = Mock(source=source)
        feed.read.side_effect = read_frame
        with (patch.dict(backend, {"monotonic": lambda: current[0]}),
              redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()),
              self.assertRaises(KeyboardInterrupt)):
            screen = backend["LiveResultScreen"](camera, "192.168.3.132", "color")
            backend["run"](feed, vision, screen, live_screen=True)
        labels = [call.args[0] for call in camera.display_overlay.call_args_list]
        self.assertEqual(labels, ["颜色 红色", "颜色 绿色", "识别重连中", "识别重连中", "颜色 蓝色"])
        self.assertEqual([json.loads(line)["status"] for line in out.getvalue().splitlines()],
                         ["ok", "ok", "offline", "ok"])
