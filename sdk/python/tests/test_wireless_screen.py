"""Wireless runtime screen contracts; no emulator result verifies a panel."""

import json
import unittest

from ai_robot import (
    ConnectionLostError, DeviceError, ProtocolError, RequestTimeout,
    Robot, UnsupportedCapability,
)
from test_sdk import response
from test_wireless import WirelessWire, status


_ABSENT = object()


class ScreenWire(WirelessWire):
    def __init__(self, *, screen_capability=True, master_capability=True, display=True, pages=True,
                 mode="lan", remote_mutate=None, outer_mutate=None):
        def remote(request, result):
            op = request["op"]
            if op == "device.info":
                caps = result["data"]["capabilities"]
                caps.update(display=display, pages=pages)
                if screen_capability is not _ABSENT:
                    caps["wireless_display"] = screen_capability
            elif op == "pages.info":
                result["data"] = dict(saved=True, page_ids=["home", "detail"],
                                      physical_verified=False)
            elif op.startswith(("pages.", "display.")):
                result["data"] = dict(request["args"], state="commanded",
                                      physical_verified=False)
            return result if remote_mutate is None else remote_mutate(request, result)

        def outer(request, result):
            if request["op"] == "device.info":
                if master_capability is not _ABSENT:
                    result["data"]["capabilities"]["wireless_display"] = master_capability
            return result if outer_mutate is None else outer_mutate(request, result)

        super().__init__(snapshot=status(mode=mode), remote_mutate=remote,
                         outer_mutate=outer)


class WirelessScreenTests(unittest.TestCase):
    def connect(self, wire=None):
        wire = wire or ScreenWire()
        robot = Robot(transport=wire, heartbeat_interval=None, timeout=0.04)
        self.addCleanup(robot.close)
        return robot, wire

    @staticmethod
    def screen_requests(wire):
        return [r for r in wire.remote.requests
                if r["op"].startswith(("display.", "pages."))]

    def assert_rejected_without_send(self, wire, operation, error=ValueError):
        before = len(wire.remote.requests)
        with self.assertRaises(error):
            operation()
        self.assertEqual(len(wire.remote.requests), before)

    def test_runtime_display_and_pages_use_remote_tunnel_in_both_modes(self):
        for mode in ("lan", "espnow"):
            with self.subTest(mode=mode):
                robot, wire = self.connect(ScreenWire(mode=mode))
                with robot.wireless.node() as node:
                    self.assertEqual(node.pages.info()["page_ids"], ["home", "detail"])
                    node.pages.show()
                    node.pages.text("title", "从机页面")
                    node.pages.set_text("title", "下一页")
                    node.display.begin()
                    node.display.fill("red")
                    node.display.clear()
                    node.display.text("你好\nESP32", x=8, y=24, color="green")
                    node.display.brightness(65)
                    node.display.release()
                requests = self.screen_requests(wire)
                self.assertEqual([(r["op"], r["args"]) for r in requests], [
                    ("pages.info", {}), ("pages.show", {"id": "home"}),
                    ("pages.text", {"id": "title", "text": "从机页面"}),
                    ("pages.text", {"id": "title", "text": "下一页"}),
                    ("display.begin", {}), ("display.fill", {"color": 0xF800}),
                    ("display.fill", {"color": 0}),
                    ("display.text", dict(text="你好\nESP32", x=8, y=24, color=0x07E0)),
                    ("display.brightness", {"percent": 65}), ("display.release", {}),
                ])
                self.assertFalse(any(r["op"].startswith(("pages.", "display."))
                                     for r in wire.requests))
                self.assertNotEqual(requests[0]["session_id"], robot._session)

    def test_screen_facades_expose_only_runtime_methods(self):
        robot, _ = self.connect()
        with robot.wireless.node() as node:
            self.assertIsNot(node.display, node._robot.display)
            self.assertIsNot(node.pages, node._robot.pages)
            self.assertEqual({n for n in dir(node.display) if not n.startswith("_")},
                             {"begin", "fill", "clear", "text", "brightness", "release", "rotation"})
            self.assertEqual({n for n in dir(node.pages) if not n.startswith("_")},
                             {"info", "show", "text", "set_text"})
            for target, names in ((node.display, ("set", "configure", "unconfigure", "image", "bitmap", "rect", "line")),
                                  (node.pages, ("upload", "download", "startup", "set_startup", "clear"))):
                for name in names:
                    with self.assertRaises(AttributeError):
                        getattr(target, name)

    def test_old_or_non_boolean_screen_capability_blocks_every_screen_method(self):
        for capability in (_ABSENT, False, None, 1, "true"):
            with self.subTest(capability=capability):
                robot, wire = self.connect(ScreenWire(screen_capability=capability))
                with robot.wireless.node() as node:
                    operations = (node.pages.info, node.pages.show,
                                  lambda: node.pages.text("title", "x"),
                                  lambda: node.pages.set_text("title", "x"),
                                  node.display.begin, node.display.fill, node.display.clear,
                                  lambda: node.display.text("x"),
                                  lambda: node.display.brightness(50), node.display.release)
                    before = len(wire.remote.requests)
                    for operation in operations:
                        with self.assertRaisesRegex(UnsupportedCapability, "主.*从.*固件"):
                            operation()
                    self.assertEqual(len(wire.remote.requests), before)

    def test_display_capability_still_uses_existing_validation(self):
        robot, wire = self.connect(ScreenWire(display=False))
        with robot.wireless.node() as node:
            self.assert_rejected_without_send(wire, node.display.begin, UnsupportedCapability)
            self.assertEqual(node.pages.show()["id"], "home")

    def test_old_master_blocks_screens_but_keeps_legacy_led_and_gpio_working(self):
        for capability in (_ABSENT, False, None, 1, "true"):
            with self.subTest(capability=capability):
                robot, wire = self.connect(ScreenWire(master_capability=capability))
                with robot.wireless.node() as node:
                    node.led.set(red=0, green=8, blue=0)
                    node.gpio.write(12, 1)
                    self.assert_rejected_without_send(wire, node.pages.info, UnsupportedCapability)
                    self.assert_rejected_without_send(wire, node.pages.show, UnsupportedCapability)
                    self.assert_rejected_without_send(wire, node.display.begin, UnsupportedCapability)
                    self.assert_rejected_without_send(wire, lambda: node.display.text("x"), UnsupportedCapability)

    def test_pages_capability_still_uses_existing_validation(self):
        robot, wire = self.connect(ScreenWire(pages=False))
        with robot.wireless.node() as node:
            self.assert_rejected_without_send(wire, node.pages.info, UnsupportedCapability)
            self.assertEqual(node.display.fill()["color"], 0)

    def test_color_conversion_and_clear_reuse_display_fill(self):
        robot, _ = self.connect()
        with robot.wireless.node() as node:
            for color, expected in (("cyan", 0x07FF), ((255, 128, 0), 0xFC00), (65535, 65535)):
                self.assertEqual(node.display.fill(color)["color"], expected)
                self.assertEqual(node.display.clear(color)["color"], expected)

    def test_invalid_colors_are_rejected_before_send(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            for color in (True, -1, 65536, "orange", (0, 0, 256), [0, 0, 0]):
                with self.subTest(color=color):
                    self.assert_rejected_without_send(wire, lambda: node.display.fill(color))
                    self.assert_rejected_without_send(wire, lambda: node.display.text("x", color=color))

    def test_display_text_accepts_utf8_byte_limit_and_coordinate_boundary(self):
        robot, _ = self.connect()
        with robot.wireless.node() as node:
            result = node.display.text("汉" * 64, x=319, y=319)
            self.assertEqual(result["text"], "汉" * 64)
            self.assertEqual((result["x"], result["y"], result["color"]), (319, 319, 65535))

    def test_invalid_utf8_length_and_controls_are_rejected_before_send(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            for text in (None, "", "汉" * 65, "\ud800", "x\t", "x\x7f", "x\x85"):
                with self.subTest(text=repr(text)):
                    self.assert_rejected_without_send(wire, lambda: node.display.text(text))
                    self.assert_rejected_without_send(wire, lambda: node.pages.text("title", text))

    def test_invalid_coordinates_are_rejected_before_send(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            for value in (True, -1, 320, 1.5):
                with self.subTest(value=value):
                    self.assert_rejected_without_send(wire, lambda: node.display.text("x", x=value))
                    self.assert_rejected_without_send(wire, lambda: node.display.text("x", y=value))

    def test_brightness_boundaries_and_validation(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            for percent in (0, 100):
                self.assertEqual(node.display.brightness(percent)["percent"], percent)
            for percent in (True, -1, 101, 2.5):
                self.assert_rejected_without_send(wire, lambda: node.display.brightness(percent))

    def test_invalid_page_and_widget_ids_are_rejected_before_send(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            for name in (None, "", "0home", "two words", "页面", "a" * 25):
                with self.subTest(name=name):
                    self.assert_rejected_without_send(wire, lambda: node.pages.show(name))
                    self.assert_rejected_without_send(wire, lambda: node.pages.text(name, "x"))

    def test_non_runtime_operations_remain_blocked_by_tunnel_before_send(self):
        robot, wire = self.connect()
        with robot.wireless.node() as node:
            for op in ("config.get", "config.apply", "maintenance.enter", "program.run",
                       "pages.upload.begin", "pages.upload.chunk", "pages.upload.commit",
                       "pages.read", "pages.startup", "pages.clear", "display.bitmap",
                       "display.rect", "display.line", "wireless.request", "unknown.operation"):
                with self.subTest(op=op):
                    request = dict(kind="request", protocol_version=1, request_id="blocked",
                                   session_id=node._robot._session, op=op, args={})
                    self.assert_rejected_without_send(
                        wire, lambda: node._robot._transport.write(json.dumps(request).encode()),
                        UnsupportedCapability)

    def test_receipts_preserve_physical_verification_false_and_future_fields(self):
        def add_field(request, result):
            if request["op"].startswith(("pages.", "display.")):
                result["data"]["future"] = {"value": 3}
            return result
        robot, _ = self.connect(ScreenWire(remote_mutate=add_field))
        with robot.wireless.node() as node:
            for operation in (node.pages.info, node.pages.show, node.display.fill,
                              lambda: node.display.text("文字")):
                result = operation()
                self.assertIs(result["physical_verified"], False)
                self.assertEqual(result["future"], {"value": 3})

    def test_missing_page_error_is_preserved_and_not_retried(self):
        def reject(request, result):
            return response(request, code="DEVICE_NOT_FOUND", message="Page missing") if request["op"] == "pages.show" else result
        robot, wire = self.connect(ScreenWire(remote_mutate=reject))
        with robot.wireless.node() as node:
            with self.assertRaises(DeviceError) as caught:
                node.pages.show("missing")
            self.assertEqual(caught.exception.code, "DEVICE_NOT_FOUND")
            self.assertIn("Page missing", str(caught.exception))
            self.assertEqual(len(self.screen_requests(wire)), 1)

    def test_hardware_errors_including_clear_and_release_are_preserved(self):
        def reject(request, result):
            return response(request, code="HARDWARE_ERROR", message="panel fault") if request["op"].startswith(("pages.", "display.")) else result
        robot, wire = self.connect(ScreenWire(remote_mutate=reject))
        with robot.wireless.node() as node:
            for operation in (node.display.begin, node.display.clear, node.display.release,
                              node.pages.show, lambda: node.pages.text("title", "x")):
                before = len(self.screen_requests(wire))
                with self.assertRaises(DeviceError) as caught:
                    operation()
                self.assertEqual(caught.exception.code, "HARDWARE_ERROR")
                self.assertIn("panel fault", str(caught.exception))
                self.assertEqual(len(self.screen_requests(wire)), before + 1)

    def test_bridge_timeout_preserves_unknown_result_without_replay(self):
        def timeout(request, result):
            if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "pages.show":
                return response(request, code="DEVICE_TIMEOUT", message="result unknown")
            return result
        robot, wire = self.connect(ScreenWire(outer_mutate=timeout))
        with robot.wireless.node() as node:
            with self.assertRaises(DeviceError) as caught:
                node.pages.show("detail")
            self.assertEqual(caught.exception.code, "DEVICE_TIMEOUT")
            self.assertIn("unknown", str(caught.exception))
            self.assertEqual(len(self.screen_requests(wire)), 1)

    def test_usb_timeout_is_preserved_without_replay(self):
        def drop(request, result):
            if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "display.text":
                return None
            return result
        robot, wire = self.connect(ScreenWire(outer_mutate=drop))
        with robot.wireless.node() as node:
            with self.assertRaises(RequestTimeout):
                node.display.text("一次")
            self.assertEqual(len(self.screen_requests(wire)), 1)

    def test_malformed_screen_reply_is_preserved_without_replay(self):
        def corrupt(request, result):
            if request["op"] == "wireless.request" and request["args"]["request"]["op"] == "display.begin":
                result["data"]["response"]["request_id"] = "wrong-id"
            return result
        robot, wire = self.connect(ScreenWire(outer_mutate=corrupt))
        with robot.wireless.node() as node:
            with self.assertRaises(ProtocolError):
                node.display.begin()
            self.assertEqual(len(self.screen_requests(wire)), 1)

    def test_close_error_after_screen_use_remains_visible_and_releases_node(self):
        def reject(request, result):
            return response(request, code="HARDWARE_ERROR", message="screen release failed") if request["op"] == "session.close" else result
        robot, wire = self.connect(ScreenWire(remote_mutate=reject))
        node = robot.wireless.node()
        node.display.begin()
        with self.assertRaises(DeviceError) as caught:
            node.close()
        self.assertEqual(caught.exception.code, "HARDWARE_ERROR")
        self.assertTrue(node._robot._closed)
        self.assertFalse(node._robot._thread.is_alive())
        self.assertIsNone(robot.wireless._node)
        self.assertEqual(sum(r["op"] == "session.close" for r in wire.remote.requests), 1)

    def test_closed_node_facades_cannot_send_more_requests(self):
        robot, wire = self.connect()
        node = robot.wireless.node()
        node.pages.show()
        node.close()
        for operation in (node.pages.info, node.pages.show, node.display.clear,
                          lambda: node.display.text("closed")):
            self.assert_rejected_without_send(wire, operation, ConnectionLostError)


if __name__ == "__main__":
    unittest.main()
