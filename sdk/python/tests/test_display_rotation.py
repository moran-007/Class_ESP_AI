"""Runtime rotation SDK contracts; replies do not verify a physical panel."""
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from ai_robot import DeviceError, ProtocolError, Robot, UnsupportedCapability
from test_sdk import ScriptTransport, response
from test_wireless_screen import ScreenWire


def rotation_data(value):
    width, height = (160, 128) if value % 2 else (128, 160)
    return dict(rotation=value, width=width, height=height, cleared=True,
                state="commanded", physical_verified=False)


def local_wire(capability=True, change=None):
    def mutate(request, result):
        if request["op"] == "device.info":
            result["data"]["capabilities"].update(display=True, display_rotation=capability)
        elif request["op"] == "display.rotation":
            result["data"] = rotation_data(request["args"]["rotation"])
            if change is not None:
                return change(request, result)
        return result
    return ScriptTransport(mutate=mutate)


def remote_wire(master_capability=True, slave_capability=True):
    def remote(request, result):
        if request["op"] == "device.info":
            result["data"]["capabilities"]["display_rotation"] = slave_capability
        elif request["op"] == "device.status":
            result["data"]["display"] = dict(configured=True, panel="st7735s_128x160",
                                              width=160, height=128, rotation=1)
        elif request["op"] == "display.rotation":
            result["data"] = rotation_data(request["args"]["rotation"])
        return result
    def outer(request, result):
        if request["op"] == "device.info":
            result["data"]["capabilities"]["display_rotation"] = master_capability
        return result
    return ScreenWire(remote_mutate=remote, outer_mutate=outer)


class DisplayRotationSDKTests(unittest.TestCase):
    def connect(self, wire):
        robot = Robot(transport=wire, heartbeat_interval=None, timeout=.05)
        self.addCleanup(robot.close)
        return robot

    def test_local_all_rotations_use_one_runtime_request_and_return_dimensions(self):
        wire = local_wire()
        robot = self.connect(wire)
        for value in range(4):
            self.assertEqual(robot.display.rotation(value), rotation_data(value))
        self.assertEqual([(r["op"], r["args"]) for r in wire.requests[2:]],
                         [("display.rotation", {"rotation": v}) for v in range(4)])

    def test_local_old_or_non_boolean_capability_rejected_before_send(self):
        for capability in (False, None, 1, "true"):
            wire = local_wire(capability)
            robot = self.connect(wire)
            before = len(wire.requests)
            with self.assertRaises(UnsupportedCapability):
                robot.display.rotation(0)
            self.assertEqual(len(wire.requests), before)

    def test_invalid_rotations_rejected_before_send(self):
        wire = local_wire()
        robot = self.connect(wire)
        before = len(wire.requests)
        for value in (-1, 4, True, False, 1.0, "1", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                robot.display.rotation(value)
        self.assertEqual(len(wire.requests), before)

    def test_remote_rotation_uses_authenticated_node_session(self):
        wire = remote_wire()
        robot = self.connect(wire)
        with robot.wireless.node() as node:
            result = node.display.rotation(0)
            self.assertEqual(result, rotation_data(0))
            sent = [r for r in wire.remote.requests if r["op"] == "display.rotation"]
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0]["args"], {"rotation": 0})
            self.assertEqual(sent[0]["session_id"], node._robot._session)
            self.assertNotEqual(sent[0]["session_id"], robot._session)

    def test_remote_requires_new_capability_on_both_boards_before_send(self):
        for master, slave in ((False, True), (True, False), (None, True), (True, 1)):
            wire = remote_wire(master, slave)
            robot = self.connect(wire)
            with robot.wireless.node() as node:
                before = len(wire.remote.requests)
                with self.assertRaises(UnsupportedCapability):
                    node.display.rotation(0)
                self.assertEqual(len(wire.remote.requests), before)

    def test_invalid_receipt_does_not_silently_succeed_or_repeat_action(self):
        for update in (dict(rotation=1), dict(width=0), dict(height=True),
                       dict(cleared=False), dict(state="done"), dict(physical_verified=True)):
            def change(request, result):
                result["data"].update(update)
                return result
            wire = local_wire(change=change)
            robot = self.connect(wire)
            with self.assertRaises(ProtocolError):
                robot.display.rotation(0)
            self.assertEqual(sum(r["op"] == "display.rotation" for r in wire.requests), 1)

    def test_device_failure_is_preserved_without_retry(self):
        wire = local_wire(change=lambda req, res: response(req, code="HARDWARE_ERROR"))
        robot = self.connect(wire)
        with self.assertRaises(DeviceError) as error:
            robot.display.rotation(0)
        self.assertEqual(error.exception.code, "HARDWARE_ERROR")
        self.assertEqual(sum(r["op"] == "display.rotation" for r in wire.requests), 1)

    def test_interactive_example_switches_and_redraws_last_text(self):
        path = Path(__file__).resolve().parents[3] / "examples/portable/44_wireless_screen_interactive.py"
        spec = spec_from_file_location("screen44", path)
        example = module_from_spec(spec)
        spec.loader.exec_module(example)
        wire = remote_wire()
        def robot(**options):
            options.pop("port")
            return Robot(transport=wire, heartbeat_interval=None, **options)
        inputs = (r"新文字\n第二行", "x" * 193, "/p", "/l", "/r2", "/r3", "/r", "/q")
        with patch.object(example, "Robot", side_effect=robot), patch("builtins.input", side_effect=inputs), redirect_stdout(StringIO()):
            example.main()
        rotations = [r["args"]["rotation"] for r in wire.remote.requests if r["op"] == "display.rotation"]
        self.assertEqual(rotations, [0, 3, 2, 3])
        texts = [r["args"]["text"] for r in wire.remote.requests if r["op"] == "display.text"]
        self.assertEqual(texts, ["1234\n9999"] + ["新文字\n第二行"] * 5)
        self.assertTrue(wire.closed)

    def test_example_legacy_text_stays_usable_when_rotation_is_not_supported(self):
        path = Path(__file__).resolve().parents[3] / "examples/portable/44_wireless_screen_interactive.py"
        spec = spec_from_file_location("screen44legacy", path)
        example = module_from_spec(spec)
        spec.loader.exec_module(example)
        wire = remote_wire(False, False)
        def robot(**options):
            options.pop("port")
            return Robot(transport=wire, heartbeat_interval=None, **options)
        with patch.object(example, "Robot", side_effect=robot), patch("builtins.input", side_effect=("/p", "/q")), redirect_stdout(StringIO()):
            example.main()
        self.assertFalse(any(r["op"] == "display.rotation" for r in wire.remote.requests))
        self.assertEqual([r["args"]["text"] for r in wire.remote.requests
                          if r["op"] == "display.text"], ["1234\n9999"])

    def test_example_initial_rotation_applies_before_first_text(self):
        path = Path(__file__).resolve().parents[3] / "examples/portable/44_wireless_screen_interactive.py"
        spec = spec_from_file_location("screen44initial", path)
        example = module_from_spec(spec)
        spec.loader.exec_module(example)
        wire = remote_wire()
        def robot(**options):
            options.pop("port")
            return Robot(transport=wire, heartbeat_interval=None, **options)
        with patch.object(example, "Robot", side_effect=robot), redirect_stdout(StringIO()):
            example.main(hold=0, rotation=0)
        frames = [r for r in wire.remote.requests if r["op"].startswith("display.")]
        self.assertEqual([r["op"] for r in frames],
                         ["display.begin", "display.rotation", "display.fill", "display.text"])
        self.assertEqual(frames[1]["args"], {"rotation": 0})


if __name__ == "__main__":
    unittest.main()
