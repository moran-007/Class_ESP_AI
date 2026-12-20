import base64
import binascii
import io
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from PIL import Image

from ai_robot import ProtocolError, UnsupportedCapability
from ai_robot.camera import Camera, CameraSettings, _decode


class Board:
    _read_only = False

    def __init__(self, payload, **meta):
        self._info = {"capabilities": {"camera": True}}
        self.calls = []
        self.requested_format = None
        self.payload = payload
        self.meta = {"frame_id": 7, "bytes": len(payload), "crc32": binascii.crc32(payload),
                     "sensor_pid": 38, **meta}

    def _request(self, op, args=None):
        self.calls.append(op)
        if op == "camera.capture":
            self.requested_format = args["format"]
            return self.meta
        if op == "camera.release":
            return {"released": True}
        chunk = self.payload[args["offset"]:args["offset"] + 768]
        return {**args, "bytes": len(chunk), "data": base64.b64encode(chunk).decode("ascii")}


class CameraTest(unittest.TestCase):
    def test_live_display_commands_require_local_control_and_validate_labels(self):
        class Receiver:
            _info = {"capabilities": {"camera_display_live": True}}
            _read_only = True

            def _request(self, op, args=None):
                return op, args

        board = Receiver()
        camera = Camera(board)
        with self.assertRaises(UnsupportedCapability):
            camera.begin_live_display("192.168.3.132")
        board._read_only = False
        with self.assertRaises(ValueError):
            camera.begin_live_display("127.0.0.1")
        for bad in ("line\nline", "x" * 97, "\ud800", 12):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                camera.display_overlay(bad)
        self.assertEqual(camera.begin_live_display("192.168.3.132"),
                         ("camera.display.live", {"host": "192.168.3.132"}))
        self.assertEqual(camera.display_overlay("手势 点赞", "颜色 红色"),
                         ("camera.display.overlay", {"lines": ["手势 点赞", "颜色 红色"]}))

    def test_standalone_status_and_persistent_switch(self):
        class WebBoard:
            _read_only = True
            _info = {"capabilities": {"camera_web": True}}

            def _request(self, op, args=None):
                return {"op": op, "args": args}

        board = WebBoard()
        camera = Camera(board)
        self.assertEqual(camera.web_status(), {"op": "camera.web.status", "args": None})
        with self.assertRaises(UnsupportedCapability):
            camera.configure_web(enabled=False)
        board._read_only = False
        with self.assertRaises(ValueError):
            camera.configure_web(enabled=1)
        self.assertEqual(camera.configure_web(enabled=False),
                         {"op": "camera.web.set", "args": {"enabled": False}})

    def test_board_display_source_and_read_only_query(self):
        class Receiver:
            _info = {"capabilities": {"camera_display": True, "camera_display_mirror": True,
                                      "camera_display_spi_clock": True}}
            _read_only = True

            def _request(self, op, args=None):
                return op, args

        board = Receiver()
        camera = Camera(board)
        self.assertEqual(camera.display_status(), ("camera.display.status", None))
        with self.assertRaises(UnsupportedCapability):
            camera.configure_display(host=None)
        board._read_only = False
        for host in ("http://192.168.4.2", "127.0.0.1", "255.255.255.255"):
            with self.assertRaises(ValueError):
                camera.configure_display(host=host)
        self.assertEqual(camera.configure_display(host="192.168.4.2", format="rgb565"),
                         ("camera.display.set", {"host": "192.168.4.2", "format": "rgb565"}))
        self.assertEqual(camera.configure_display(host=None),
                         ("camera.display.set", {"host": "", "format": "jpeg"}))
        self.assertEqual(camera.configure_display(host="192.168.4.2", mirror_x=True),
                         ("camera.display.set", {"host": "192.168.4.2", "format": "jpeg", "mirror_x": True}))
        with self.assertRaises(ValueError):
            camera.configure_display(host="192.168.4.2", mirror_x=1)
        self.assertEqual(camera.configure_display(host="192.168.4.2", spi_hz=12_000_000),
                         ("camera.display.set", {"host": "192.168.4.2", "format": "jpeg", "spi_hz": 12_000_000}))
        with self.assertRaises(UnsupportedCapability):
            camera.configure_display(host="192.168.4.2", spi_hz=15_000_000)
        board._info["capabilities"]["display_spi_15mhz"] = True
        self.assertEqual(camera.configure_display(host="192.168.4.2", spi_hz=15_000_000),
                         ("camera.display.set", {"host": "192.168.4.2", "format": "jpeg", "spi_hz": 15_000_000}))
        with self.assertRaises(ValueError):
            camera.configure_display(host="192.168.4.2", spi_hz=16_000_000)
        board._info["capabilities"]["camera_display_spi_clock"] = False
        with self.assertRaises(UnsupportedCapability):
            camera.configure_display(host="192.168.4.2", spi_hz=8_000_000)
        board._info["capabilities"]["camera_display_mirror"] = False
        with self.assertRaises(UnsupportedCapability):
            camera.configure_display(host="192.168.4.2", mirror_x=True)

    def test_rgb565_expands_all_component_values(self):
        width = height = 256
        stride = width * 2 + 1
        expected_rgb = bytearray()
        for word in range(65536):
            red, green, blue = word >> 11, (word >> 5) & 63, word & 31
            expected_rgb.extend(((red << 3) | (red >> 2), (green << 2) | (green >> 4),
                                 (blue << 3) | (blue >> 2)))
        expected_bgr = bytearray(expected_rgb)
        expected_bgr[0::3], expected_bgr[2::3] = expected_rgb[2::3], expected_rgb[0::3]
        for order in ("big", "little"):
            rows = [b"".join(word.to_bytes(2, order) for word in range(start, start + width)) + b"\xff"
                    for start in range(0, 65536, width)]
            meta = {"byte_order": order, "stride_bytes": stride}
            for channel_order, expected in (("rgb", expected_rgb), ("bgr", expected_bgr)):
                with self.subTest(order=order, channel_order=channel_order):
                    settings = CameraSettings(channel_order=channel_order)
                    self.assertEqual(_decode(meta, b"".join(rows), width, height, "rgb565", settings), expected)

    def test_wifi_uses_binary_rgb565_and_closes_the_usb_endpoint(self):
        payload = b"\xf8\x00\x00\x1f"
        token = "0123456789abcdef" * 2

        class Frames(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            count = 0

            def do_GET(self):
                self.server.RequestHandlerClass.count += 1
                if self.path != "/frame" or self.headers.get("Authorization") != f"Bearer {token}":
                    self.send_error(401)
                    return
                self.send_response(200)
                for key, value in {
                    "Content-Type": "application/octet-stream", "Content-Length": len(payload),
                    "X-Camera-Frame": self.count, "X-Camera-Format": "rgb565", "X-Camera-Width": 2,
                    "X-Camera-Height": 1, "X-Camera-Sensor": 0x2145,
                    "X-Camera-Crc32": binascii.crc32(payload), "X-Camera-Stride": 4,
                    "X-Camera-Byte-Order": "big", "X-Camera-Age-Ms": 15,
                }.items():
                    self.send_header(key, str(value))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Frames)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        class WifiBoard:
            _read_only = False
            _info = {"capabilities": {"camera": True, "camera_wifi": True}}

            def __init__(self):
                self.calls = []

            def _request(self, op, args=None):
                self.calls.append((op, args))
                if op == "camera.wifi.start":
                    return {"ip": "127.0.0.1", "port": server.server_port, "token": token}
                if op == "camera.wifi.stop":
                    return {"stopped": True}
                raise AssertionError(op)

        board = WifiBoard()
        camera = Camera(board)
        camera.set(model="gc2640")
        with camera.stream() as stream:
            one = stream.capture().frame
            two = stream.capture().frame
            self.assertEqual(one.source, "board-camera-wifi")
            self.assertEqual((one.frame_id, two.frame_id), ("1", "2"))
            self.assertEqual(two.pixels, bytes((255, 0, 0, 0, 0, 255)))
            with self.assertRaises(ProtocolError):
                camera.capture()
        self.assertEqual(board.calls, [("camera.wifi.start", {"format": "rgb565"}), ("camera.wifi.stop", None)])

    def test_sensor_model_selects_native_format_and_returns_detected_name(self):
        board = Board(b"\x07\xe0", sensor_pid=0x2145, pixel_format="rgb565",
                      width=1, height=1, stride_bytes=2, byte_order="big")
        camera = Camera(board)
        settings = camera.set(model="GC2640", white_balance=(1, 0.94, 1))
        self.assertEqual(settings.model, "gc2145")
        shot = camera.capture()
        self.assertEqual((shot.sensor_model, board.requested_format), ("gc2145", "rgb565"))
        self.assertEqual(shot.frame.pixels, bytes((0, 240, 0)))
        with self.assertRaises(UnsupportedCapability):
            camera.capture(format="jpeg")

    def test_wrong_model_releases_before_downloading_frame(self):
        board = Board(b"", sensor_pid=0x2145, pixel_format="rgb565", width=1, height=1)
        board.meta["bytes"] = 2
        camera = Camera(board)
        camera.set(model="ov5640")
        with self.assertRaisesRegex(ProtocolError, "ov5640.*gc2145"):
            camera.capture()
        self.assertEqual(board.calls, ["camera.capture", "camera.release"])

    def test_color_layout_override_corrects_one_frame(self):
        board = Board(b"\x00\xf8\xe0\x07", pixel_format="rgb565",
                      width=2, height=1, stride_bytes=4, byte_order="big")
        camera = Camera(board)
        camera.set(model="OV2640", format="rgb565", byte_order="little",
                   channel_order="bgr", white_balance=(1, .5, 2))
        self.assertEqual(camera.capture().frame.pixels, bytes((0, 0, 255, 0, 128, 0)))

    def test_unrecognized_name_and_invalid_balance_leave_previous_settings(self):
        board = Board(b"\x07\xe0", pixel_format="rgb565", width=1, height=1,
                      stride_bytes=2, byte_order="big", sensor_pid=0x3660)
        camera = Camera(board)
        camera.set(model="OV3660", format="jpeg", white_balance=(1, .8, 1))
        with self.assertRaisesRegex(ValueError, "OV3660"):
            camera.set(model="OV3360")
        with self.assertRaises(ValueError):
            camera.set(white_balance=(1, float("nan"), 1))
        shot = camera.capture(format="rgb565")
        self.assertEqual((shot.sensor_model, shot.frame.pixels), ("ov3660", bytes((0, 204, 0))))

    def test_rgb565_with_row_padding_and_byte_order(self):
        for order in ("big", "little"):
            with self.subTest(order=order):
                first = b"".join(v.to_bytes(2, order) for v in (0xf800, 0x07e0, 0x001f))
                second = b"".join(v.to_bytes(2, order) for v in (0, 0xffff, 0))
                board = Board(first + b"pad!" + second + b"pad!", pixel_format="rgb565",
                              width=3, height=2, stride_bytes=10, byte_order=order)
                shot = Camera(board).capture()
                self.assertEqual(shot.frame.pixels, bytes((255, 0, 0, 0, 255, 0, 0, 0, 255,
                                                          0, 0, 0, 255, 255, 255, 0, 0, 0)))
                self.assertEqual(board.calls, ["camera.capture", "camera.read", "camera.release"])

    def test_jpeg_multichunk(self):
        payload = io.BytesIO()
        with Image.frombytes("RGB", (32, 24), bytes(range(256)) * 9) as image:
            image.save(payload, format="JPEG")
        board = Board(payload.getvalue(), pixel_format="jpeg", width=32, height=24)
        shot = Camera(board).capture(format="jpeg")
        self.assertGreater(board.calls.count("camera.read"), 1)
        self.assertEqual((shot.frame.width, shot.frame.height, shot.frame.pixel_format), (32, 24, "rgb24"))
        self.assertEqual(board.calls[-1], "camera.release")

    def test_crc_failure_releases(self):
        board = Board(b"\x00\x00", pixel_format="rgb565", width=1, height=1, crc32=0)
        with self.assertRaises(ProtocolError):
            Camera(board).capture(format="rgb565")
        self.assertEqual(board.calls[-1], "camera.release")

    def test_no_capability_no_wire_request(self):
        board = Board(b"")
        board._info["capabilities"].clear()
        with self.assertRaises(UnsupportedCapability):
            Camera(board).capture()
        self.assertEqual(board.calls, [])
