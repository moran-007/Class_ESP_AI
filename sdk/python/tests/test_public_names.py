"""The readable SDK names must emit the same operation and accept the same arguments."""

import unittest

from ai_robot import Program, Robot, VoiceClient
from test_sdk import ScriptTransport
from test_wifi import wifi_response


class PublicNamesTests(unittest.TestCase):
    def test_new_method_names_keep_the_same_signature_and_implementation(self):
        with Robot(transport=ScriptTransport(), heartbeat_interval=None) as robot:
            program = Program()
            actions = (
                (robot.led, {"set_color": "color", "set_rgb": "set"}),
                (robot.pwm, {"set_duty": "write"}),
                (robot.display, {"draw_text": "text", "draw_rect": "rect", "draw_line": "line",
                                 "draw_bitmap": "bitmap", "draw_image": "image", "set_brightness": "brightness"}),
                (robot.pages, {"set_text": "text", "set_startup": "startup"}),
                (robot.program, {"start_recording": "begin", "finish_recording": "end", "cancel_recording": "cancel"}),
                (robot.ai, {"set_device_id": "AIID", "set_token": "AItoken",
                            "start_recording": "record_start", "finish_recording": "record_end"}),
                (VoiceClient, {"set_device_id": "AIID", "set_token": "AItoken"}),
                (program.led, {"set_color": "color", "set_rgb": "set"}),
                (program.pwm, {"set_duty": "write"}),
                (program.display, {"draw_text": "text", "draw_rect": "rect", "draw_line": "line",
                                   "set_brightness": "brightness"}),
                (robot.wifi, {"forget_network": "clear"}),
            )
            for module, aliases in actions:
                for name, old_name in aliases.items():
                    with self.subTest(name=name, old_name=old_name):
                        self.assertEqual(getattr(module, name), getattr(module, old_name))

    def test_wifi_names_preserve_legacy_keyword_calls_and_board_requests(self):
        wire = ScriptTransport(wifi_response)
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            legacy = robot.setwifi(name="创客教室", password="synthetic-password", progress=False)
            current = robot.wifi.provision(ssid="创客教室", password="synthetic-password", progress=False)
            self.assertEqual(legacy, current)
            self.assertEqual(robot.wifi.list_connected(), robot.listwifi())
        self.assertEqual([request["op"] for request in wire.requests], [
            "device.info", "session.open", "wifi.connect", "wifi.connect", "wifi.status", "wifi.status", "session.close",
        ])
        self.assertEqual(wire.requests[2]["args"], wire.requests[3]["args"])


if __name__ == "__main__":
    unittest.main()
