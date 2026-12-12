"""SD report validation and one-shot behavior; no physical card is accessed."""
import copy
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from ai_robot import ProtocolError, Robot, UnsupportedCapability
from ai_robot.sd import Sd
from test_sdk import ScriptTransport


def snapshot(**updates):
    value = dict(tested=False, present=None, initialized=False, read_ok=False,
                 cleanup_ok=True, pins_claimed=False, card_type="none",
                 capacity_bytes=0, sector_size=0, sector0_crc32=0, error="",
                 pins=dict(clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5),
                 frequency_khz=20000, bus_width=4, filesystem_mounted=False,
                 physical_verified=False)
    value.update(updates)
    return value


class SdSDKTests(unittest.TestCase):
    def connect(self, capability=True, report=None, **options):
        def mutate(request, response):
            if request["op"] == "device.info":
                response["data"]["capabilities"]["sd_probe"] = capability
            elif request["op"].startswith("sd."):
                response["data"] = copy.deepcopy(report if report is not None else snapshot())
            return response
        wire = ScriptTransport(mutate=mutate)
        robot = Robot(transport=wire, heartbeat_interval=None, **options)
        self.addCleanup(robot.close)
        return Sd(robot), robot, wire

    def test_robot_exposes_sd_and_default_probe_is_one_request(self):
        _, robot, wire = self.connect()
        self.assertIsInstance(robot.sd, Sd)
        before = len(wire.requests)
        result = robot.sd.probe()
        self.assertEqual(len(wire.requests), before + 1)
        self.assertEqual(wire.requests[-1]["op"], "sd.probe")
        self.assertEqual(wire.requests[-1]["args"],
                         dict(clk=1, cmd=8, d0=13, d1=2, d2=9, d3=12, cd=5,
                              frequency_khz=20000))
        self.assertFalse(result["filesystem_mounted"])
        self.assertFalse(result["physical_verified"])

    def test_read_only_connection_can_query_cached_status_but_cannot_probe_or_release(self):
        sd, _, wire = self.connect(read_only=True)
        before = len(wire.requests)
        self.assertFalse(sd.status()["tested"])
        self.assertEqual(wire.requests[-1]["op"], "sd.status")
        self.assertEqual(len(wire.requests), before + 1)
        before = len(wire.requests)
        for operation in (sd.probe, sd.release):
            with self.assertRaises(UnsupportedCapability):
                operation()
        self.assertEqual(len(wire.requests), before)
        self.assertFalse(any(request["op"].startswith("session.") for request in wire.requests))

    def test_disabled_cd_and_minimum_clock_are_explicit_and_release_is_single_request(self):
        sd, _, wire = self.connect()
        sd.probe(cd=-1, frequency_khz=400)
        self.assertEqual(wire.requests[-1]["args"]["cd"], -1)
        self.assertEqual(wire.requests[-1]["args"]["frequency_khz"], 400)
        before = len(wire.requests)
        sd.release()
        self.assertEqual(len(wire.requests), before + 1)
        self.assertEqual(wire.requests[-1]["op"], "sd.release")
        self.assertEqual(wire.requests[-1]["args"], {})

    def test_old_firmware_is_rejected_before_sd_io(self):
        for capability in (False, None, 1, "true"):
            with self.subTest(capability=capability):
                sd, _, wire = self.connect(capability)
                before = len(wire.requests)
                for operation in (sd.status, sd.probe, sd.release):
                    with self.assertRaises(UnsupportedCapability):
                        operation()
                self.assertEqual(len(wire.requests), before)

    def test_invalid_arguments_never_send_requests(self):
        sd, robot, wire = self.connect()
        invalid = ({"clk": True}, {"cmd": 8.0}, {"d0": "13"}, {"d1": None},
                   {"d2": -1}, {"cd": -2}, {"cd": False}, {"cd": 1}, {"d3": 9},
                   {"frequency_khz": True}, {"frequency_khz": 400.0},
                   {"frequency_khz": 399}, {"frequency_khz": 20001})
        invalid += tuple({"clk": pin} for pin in (0, 3, 19, 20, 22, 25, 26, 37, 43, 44, 45, 46, 48, 49))
        for options in invalid:
            with self.subTest(options=options):
                before = len(wire.requests)
                with self.assertRaises(ValueError):
                    sd.probe(**options)
                self.assertEqual(len(wire.requests), before)
        robot._info["builtin_led"] = {"pin": 38}
        before = len(wire.requests)
        with self.assertRaises(ValueError):
            sd.probe(clk=38)
        self.assertEqual(len(wire.requests), before)

    def test_missing_card_and_read_failure_return_reports_without_retry(self):
        for report in (snapshot(tested=True, present=False, error="NO_CARD"),
                       snapshot(tested=True, present=True, initialized=True, card_type="sd",
                                capacity_bytes=2**35, sector_size=512, error="READ_FAILED"),
                       snapshot(tested=True, present=True, pins_claimed=True,
                                cleanup_ok=False, error="CLEANUP_FAILED")):
            with self.subTest(error=report["error"]):
                sd, _, wire = self.connect(report=report)
                before = len(wire.requests)
                self.assertEqual(sd.probe(), report)
                self.assertEqual(len(wire.requests), before + 1)

    def test_success_preserves_crc_and_uint64_capacity(self):
        report = snapshot(tested=True, present=True, initialized=True, read_ok=True,
                          card_type="sd", capacity_bytes=2**64 - 1,
                          sector_size=512, sector0_crc32=2**32 - 1)
        sd, _, _ = self.connect(report=report)
        self.assertEqual(sd.probe(), report)

    def test_every_report_field_is_required(self):
        for key in snapshot():
            with self.subTest(key=key):
                report = snapshot()
                del report[key]
                sd, _, _ = self.connect(report=report)
                with self.assertRaises(ProtocolError):
                    sd.status()

    def test_invalid_types_ranges_and_claimed_verification_are_rejected(self):
        invalid = ({"tested": 1}, {"present": 0}, {"initialized": 1}, {"read_ok": 1},
                   {"cleanup_ok": 1}, {"pins_claimed": 0}, {"card_type": "sdhc"},
                   {"capacity_bytes": True}, {"capacity_bytes": -1}, {"capacity_bytes": 2**64},
                   {"sector_size": 512.0}, {"sector_size": 2**32},
                   {"sector0_crc32": True}, {"sector0_crc32": -1}, {"sector0_crc32": 2**32},
                   {"error": None}, {"pins": []}, {"frequency_khz": True},
                   {"frequency_khz": 399}, {"frequency_khz": 20001},
                   {"bus_width": True}, {"bus_width": 1}, {"bus_width": 4.0},
                   {"filesystem_mounted": True}, {"filesystem_mounted": 0},
                   {"physical_verified": True}, {"physical_verified": 0},
                   {"read_ok": True})
        invalid += tuple({"pins": dict(snapshot()["pins"], **{name: value})}
                         for name, value in (("clk", True), ("cd", -2), ("d0", 8), ("d3", 48)))
        for updates in invalid:
            with self.subTest(updates=updates):
                sd, _, _ = self.connect(report=snapshot(**updates))
                with self.assertRaises(ProtocolError):
                    sd.status()


class SdHardwareScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[3] / "tests" / "hardware" / "05_sd.py"
        spec = importlib.util.spec_from_file_location("sd_hardware_probe", path)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_no_run_means_no_connection(self):
        with patch.object(sys, "argv", ["05_sd.py", "--port", "COM5"]), \
                patch.object(self.module, "Robot") as robot, redirect_stdout(StringIO()):
            self.assertEqual(self.module.main(), 0)
            robot.assert_not_called()

    def test_missing_port_does_not_connect(self):
        with patch.object(sys, "argv", ["05_sd.py", "--run"]), \
                patch.object(self.module, "Robot") as robot, redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                self.module.main()
            self.assertEqual(error.exception.code, 2)
            robot.assert_not_called()

    def test_run_probes_once_and_cleanup_failure_is_failure(self):
        with patch.object(sys, "argv", ["05_sd.py", "--port", "COM5", "--run"]), \
                patch.object(self.module, "Robot") as robot, redirect_stdout(StringIO()):
            session = robot.return_value.__enter__.return_value
            session.get_info.return_value = {"capabilities": {"sd_probe": True}}
            session.sd.probe.return_value = snapshot(tested=True, present=True, initialized=True,
                                                     read_ok=True, card_type="sd", capacity_bytes=2**35,
                                                     sector_size=512, cleanup_ok=False,
                                                     pins_claimed=True, error="CLEANUP_FAILED")
            self.assertEqual(self.module.main(), 1)
            robot.assert_called_once_with(port="COM5", timeout=15.0, read_only=False)
            session.sd.probe.assert_called_once()
            session.sd.release.assert_not_called()

    def test_run_missing_card_fails_and_complete_read_passes(self):
        for report, expected in ((snapshot(tested=True, present=False, error="NO_CARD"), 1),
                                 (snapshot(tested=True, present=True, initialized=True, read_ok=True,
                                           card_type="sd", capacity_bytes=2**35, sector_size=512), 0)):
            with self.subTest(error=report["error"]), \
                    patch.object(sys, "argv", ["05_sd.py", "--port", "COM5", "--run"]), \
                    patch.object(self.module, "Robot") as robot, redirect_stdout(StringIO()):
                session = robot.return_value.__enter__.return_value
                session.get_info.return_value = {"capabilities": {"sd_probe": True}}
                session.sd.probe.return_value = report
                self.assertEqual(self.module.main(), expected)
                session.sd.probe.assert_called_once()

    def test_status_uses_read_only_connection_and_never_probes(self):
        with patch.object(sys, "argv", ["05_sd.py", "--port", "COM5", "--run", "--status"]), \
                patch.object(self.module, "Robot") as robot, redirect_stdout(StringIO()):
            session = robot.return_value.__enter__.return_value
            session.get_info.return_value = {"capabilities": {"sd_probe": True}}
            session.sd.status.return_value = snapshot()
            self.assertEqual(self.module.main(), 0)
            robot.assert_called_once_with(port="COM5", timeout=15.0, read_only=True)
            session.sd.status.assert_called_once()
            session.sd.probe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
