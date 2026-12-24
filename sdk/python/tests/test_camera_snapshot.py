"""Exercise the single-frame CAM client against an explicit loopback endpoint."""
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from threading import Thread
from time import monotonic, sleep
import unittest
from zlib import crc32

from PIL import Image

from ai_robot.camera_snapshot import read_camera_frame
from ai_robot.errors import ConnectionLostError, ProtocolError, RequestTimeout


@contextmanager
def _camera_server(body, *, headers=None, status=200, delay=0):
    requests = []
    response_headers = {
        "Content-Type": "image/jpeg", "Content-Length": str(len(body)),
        "X-Camera-Format": "jpeg", "X-Camera-Width": "320", "X-Camera-Height": "240",
        "X-Camera-Frame": "7", "X-Camera-Sensor": str(0x3660),
        "X-Camera-Crc32": str(crc32(body)), "X-Camera-Age-Ms": "250",
    }
    response_headers.update(headers or {})

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def do_GET(self):
            requests.append(self.path)
            if status is None:
                return
            self.send_response(status)
            for name, value in response_headers.items():
                if value is not None:
                    self.send_header(name, value)
            self.end_headers()
            with suppress(OSError):
                if delay:
                    for offset in range(0, len(body), 100):
                        sleep(delay)
                        self.wfile.write(body[offset:offset + 100])
                else:
                    self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        try:
            yield server.server_port, requests
        finally:
            server.shutdown()
            thread.join()


class CameraFeedTests(unittest.TestCase):
    def setUp(self):
        with Image.new("RGB", (320, 240), "red") as image, BytesIO() as encoded:
            image.save(encoded, "JPEG")
            self.jpg = encoded.getvalue()

    def test_returns_rgb_frame_with_camera_identity_and_age(self):
        with _camera_server(self.jpg) as (port, requests):
            start = monotonic()
            frame = read_camera_frame("127.0.0.1", port=port)
        self.assertEqual(requests, ["/frame?format=jpeg"])
        self.assertEqual((frame.width, frame.height, frame.pixel_format), (320, 240, "rgb24"))
        self.assertEqual((frame.frame_id, frame.source), ("7", f"board-camera:127.0.0.1:{port}"))
        self.assertEqual(len(frame.pixels), 320 * 240 * 3)
        self.assertGreater(frame.pixels[0], 240)
        self.assertGreaterEqual(frame.captured_at, start - .251)
        self.assertGreaterEqual(monotonic() - frame.captured_at, .24)

    def test_rejects_unbounded_incorrect_or_corrupt_payloads(self):
        cases = (
            {"Content-Length": None}, {"Content-Length": str(160 * 1024 + 1)},
            {"Content-Length": str(len(self.jpg) + 1)}, {"X-Camera-Crc32": "0"},
            {"X-Camera-Width": "321"}, {"X-Camera-Age-Ms": "-1"},
            {"X-Camera-Format": "rgb565"}, {"Transfer-Encoding": "chunked"},
        )
        for headers in cases:
            with self.subTest(headers=headers), _camera_server(self.jpg, headers=headers) as (port, _):
                with self.assertRaises(ProtocolError):
                    read_camera_frame("127.0.0.1", port=port)
        with Image.new("RGB", (10, 10), "red") as image, BytesIO() as encoded:
            image.save(encoded, "JPEG")
            with _camera_server(encoded.getvalue()) as (port, _):
                with self.assertRaises(ProtocolError):
                    read_camera_frame("127.0.0.1", port=port)

    def test_does_not_follow_redirect(self):
        with _camera_server(b"", status=302, headers={"Location": "/other"}) as (port, requests):
            with self.assertRaisesRegex(ProtocolError, "302"):
                read_camera_frame("127.0.0.1", port=port)
        self.assertEqual(requests, ["/frame?format=jpeg"])

    def test_total_network_deadline_with_slow_body(self):
        with _camera_server(self.jpg, delay=.04) as (port, _):
            start = monotonic()
            with self.assertRaises(RequestTimeout):
                read_camera_frame("127.0.0.1", port=port, timeout=.16)
            self.assertLess(monotonic() - start, .6)

    def test_disconnect_before_response_is_a_connection_error(self):
        with _camera_server(b"", status=None) as (port, _):
            with self.assertRaises(ConnectionLostError):
                read_camera_frame("127.0.0.1", port=port)

    def test_rejects_hostnames_public_addresses_and_invalid_arguments(self):
        for host, arguments in (
            ("camera.local", {}), ("8.8.8.8", {}), ("127.0.0.1", {"port": True}),
            ("127.0.0.1", {"timeout": float("nan")}), ("127.0.0.1", {"timeout": 31}),
        ):
            with self.subTest(host=host, arguments=arguments), self.assertRaises(ValueError):
                read_camera_frame(host, **arguments)
