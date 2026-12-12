"""SDK wire reports from production C++ DeviceCore with a simulated SD HAL."""
import os
from pathlib import Path
import unittest

from ai_robot import DeviceError, Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get("AI_MAKER_NATIVE"), "run scripts/test.ps1 for native SD integration")
class SdNativeTests(unittest.TestCase):
    def connect(self, **options):
        executable = Path(os.environ["AI_MAKER_NATIVE"]).with_name("test_sd_core.exe")
        self.assertTrue(executable.is_file(), "build native SD core before integration")
        wire = ProcessTransport(executable, "--stdio")
        self.addCleanup(wire.close)
        robot = Robot(transport=wire, heartbeat_interval=None, **options)
        self.addCleanup(robot.close)
        return robot

    def test_cpp_report_passes_sdk_schema_and_cached_status(self):
        robot = self.connect()
        self.assertFalse(robot.sd.status()["tested"])
        result = robot.sd.probe()
        self.assertTrue(result["read_ok"] and result["cleanup_ok"])
        self.assertEqual(result["card_type"], "sd")
        self.assertEqual(result["capacity_bytes"], 64 * 1024**3)
        self.assertEqual(result["sector0_crc32"], 0x12345678)
        self.assertFalse(result["pins_claimed"])
        self.assertEqual(robot.sd.status(), result)
        robot.gpio.setup(1, mode="input")
        with self.assertRaises(DeviceError) as caught:
            robot.sd.probe()
        self.assertEqual(caught.exception.code, "RESOURCE_CONFLICT")
        robot.gpio.release(1)
        self.assertTrue(robot.sd.probe(cd=-1)["read_ok"])

    def test_cached_status_works_without_owner_session(self):
        robot = self.connect(read_only=True)
        self.assertFalse(robot.sd.status()["tested"])
        self.assertIsNone(robot.sd.status()["present"])


if __name__ == "__main__":
    unittest.main()
