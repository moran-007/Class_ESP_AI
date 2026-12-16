"""Public SDK requests for the unified board and its dashboard."""
import unittest

from ai_robot import ProtocolError, Robot, UnsupportedCapability
from test_sdk import ScriptTransport


CAM_PINS = {
    "xclk": 15, "pclk": 13, "sda": 4, "scl": 5, "vsync": 6, "href": 7,
    "d0": 11, "d1": 9, "d2": 8, "d3": 10, "d4": 12, "d5": 18, "d6": 17, "d7": 16,
    "pwdn": -1, "reset": -1,
}
STATUS = {"enabled": True, "active": True, "ip": "192.0.2.3", "port": 80,
          "editable": False, "error": ""}
LAYOUT = {"title": "教室", "widgets": [{"type": "program", "label": "课堂流程"}]}


def unified(request, reply):
    op = request["op"]
    if op == "device.info":
        reply["data"]["capabilities"].update(camera_config=True, web_dashboard=True)
    elif op == "camera.config.get":
        reply["data"] = {"profile": "none", "pins": {}}
    elif op == "camera.config.set":
        profile = request["args"]["profile"]
        pins = {**CAM_PINS, **request["args"].get("pins", {})}
        reply["data"] = {"profile": profile, "pins": {} if profile == "none" else pins}
    elif op in ("web.status", "web.configure"):
        reply["data"] = {**STATUS, "token": "does-not-belong-in-status"}
    elif op == "web.dashboard.get":
        reply["data"] = LAYOUT
    return reply


class BoardWebTests(unittest.TestCase):
    def test_sensor_preset_is_independent_of_board_wiring(self):
        model = "auto"

        def with_sensor(request, reply):
            nonlocal model
            reply = unified(request, reply)
            if request["op"] == "device.info":
                reply["data"]["capabilities"]["camera_sensor_config"] = True
            elif request["op"] in ("camera.sensor.get", "camera.sensor.set"):
                if request["op"] == "camera.sensor.set":
                    model = request["args"]["model"]
                reply["data"] = {"model": model}
            return reply

        wire = ScriptTransport(with_sensor)
        with Robot(transport=wire, read_only=True) as robot:
            self.assertEqual(robot.camera.sensor_config(), {"model": "auto"})
            with self.assertRaises(UnsupportedCapability):
                robot.camera.configure_sensor(model="ov3660")
        self.assertEqual([request["op"] for request in wire.requests], ["device.info", "camera.sensor.get"])

        wire = ScriptTransport(with_sensor)
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            with self.assertRaises(ValueError):
                robot.camera.configure_sensor(model="ov3360")
            robot.maintenance.enter()
            self.assertEqual(robot.camera.configure_sensor(model="OV3660"), {"model": "ov3660"})
            self.assertEqual(wire.requests[-1]["args"], {"model": "ov3660"})
            self.assertEqual(robot.camera.board_config(), {"profile": "none", "pins": {}})
            self.assertEqual(robot.camera.sensor_config(), {"model": "ov3660"})
            self.assertEqual(robot.camera.configure_sensor(model="auto"), {"model": "auto"})

    def test_read_only_queries_open_no_control_lease_even_without_active_camera(self):
        wire = ScriptTransport(unified)
        with Robot(transport=wire, read_only=True) as robot:
            self.assertEqual(robot.camera.board_config(), {"profile": "none", "pins": {}})
            self.assertEqual(robot.web.status(), STATUS)
            self.assertEqual(robot.web.dashboard(), LAYOUT)
            for action in (
                lambda: robot.camera.configure_board(profile="n16r8-cam"),
                lambda: robot.web.configure(enabled=False),
                lambda: robot.web.set_dashboard(**LAYOUT),
            ):
                with self.assertRaises(UnsupportedCapability):
                    action()
        self.assertEqual([request["op"] for request in wire.requests],
                         ["device.info", "camera.config.get", "web.status", "web.dashboard.get"])

    def test_control_requests_preserve_board_defaults_and_omit_unset_token(self):
        wire = ScriptTransport(unified)
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            robot.maintenance.enter()
            self.assertEqual(robot.camera.configure_board(profile="external")["pins"], CAM_PINS)
            self.assertEqual(wire.requests[-1]["args"], {"profile": "external"})
            external_pins = {**CAM_PINS, "pwdn": 21}
            self.assertEqual(robot.camera.configure_board(profile="external", pins=external_pins)["pins"],
                             external_pins)
            self.assertEqual(wire.requests[-1]["args"], {"profile": "external", "pins": external_pins})
            robot.maintenance.exit()
            self.assertEqual(robot.web.configure(enabled=True), STATUS)
            self.assertEqual(wire.requests[-1]["args"], {"enabled": True})
            self.assertEqual(robot.web.configure(enabled=True, token=""), STATUS)
            self.assertEqual(wire.requests[-1]["args"], {"enabled": True, "token": ""})
            self.assertEqual(robot.web.set_dashboard(**LAYOUT), LAYOUT)
            self.assertEqual(wire.requests[-1]["args"], LAYOUT)

    def test_invalid_camera_mappings_status_tokens_and_layouts_stay_local(self):
        wire = ScriptTransport(unified)
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            for action in (
                lambda: robot.camera.configure_board(profile="CAM"),
                lambda: robot.camera.configure_board(profile="n16r8-cam", pins=CAM_PINS),
                lambda: robot.camera.configure_board(profile="external", pins={"xclk": 15}),
                lambda: robot.camera.configure_board(profile="external", pins={**CAM_PINS, "xclk": True}),
                lambda: robot.camera.configure_board(profile="external", pins={**CAM_PINS, "d3": 11}),
                lambda: robot.web.configure(enabled=1),
                lambda: robot.web.configure(enabled=True, token="safe-looking-but!"),
                lambda: robot.web.set_dashboard(title="教" * 17, widgets=LAYOUT["widgets"]),
                lambda: robot.web.set_dashboard(title="教室", widgets=LAYOUT["widgets"] * 2),
                lambda: robot.web.set_dashboard(title="教室", widgets=[{"type": "gpio", "label": "任意控制"}]),
                lambda: robot.web.set_dashboard(title="教室", widgets=[{"type": "status", "label": "a" * 33}]),
            ):
                with self.assertRaises(ValueError):
                    action()
            self.assertEqual([request["op"] for request in wire.requests], ["device.info", "session.open"])

    def test_unsupported_firmware_does_not_fabricate_capabilities(self):
        with Robot(transport=ScriptTransport(), read_only=True) as robot:
            with self.assertRaises(UnsupportedCapability):
                robot.camera.board_config()
            with self.assertRaises(UnsupportedCapability):
                robot.camera.sensor_config()
            with self.assertRaises(UnsupportedCapability):
                robot.web.status()

    def test_camera_wiring_conflict_remains_visible(self):
        def conflict(request, reply):
            reply = unified(request, reply)
            if request["op"] == "camera.config.get":
                reply["data"]["error"] = "RESOURCE_CONFLICT: GPIO 4 is in use"
            return reply

        with Robot(transport=ScriptTransport(conflict), read_only=True) as robot:
            self.assertEqual(robot.camera.board_config()["error"], "RESOURCE_CONFLICT: GPIO 4 is in use")

    def test_malformed_web_status_raises(self):
        def malformed(request, reply):
            reply = unified(request, reply)
            if request["op"] == "web.status":
                reply["data"]["editable"] = "yes"
            return reply

        with Robot(transport=ScriptTransport(malformed), read_only=True) as robot:
            with self.assertRaises(ProtocolError):
                robot.web.status()
