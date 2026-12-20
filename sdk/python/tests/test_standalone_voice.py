"""Exercise the SDK's public standalone voice commands with offline USB frames."""

import unittest

from ai_robot import ProtocolError, Robot, UnsupportedCapability
from test_sdk import ScriptTransport


AUDIO = dict(bclk=42, ws=41, din=21, dout=40, sd=39, mic_channel="left", volume=20)
COMMON = dict(enabled=True, url="https://voice.example", api_key="example-key-for-unit-tests")


def assistant_wire(*, readback=None):
    def mutate(request, response):
        op = request["op"]
        if op == "device.info":
            response["data"]["capabilities"].update(standalone_voice=True, standalone_program=True)
        if op not in ("voice.assistant.status", "voice.assistant.configure"):
            return response

        status = {"enabled": False, "active": False, "state": "disabled", "error": "", "physical_verified": False}
        if op == "voice.assistant.configure" and request["args"]["enabled"]:
            # Echo additional private fields to verify the SDK's public allowlist.
            status.update(request["args"], state="paused")
        response["data"] = status if readback is None else readback
        return response

    return ScriptTransport(mutate=mutate)


class StandaloneVoiceTests(unittest.TestCase):
    def test_gateway_profile_and_status_filter(self):
        wire = assistant_wire()
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            status = robot.ai.configure_standalone(
                **{**COMMON, "url": "https://VOICE.example:443/voice-api/v1/"},
                username="classroom", device_id="device.01",
            )
        save = wire.requests[2]
        self.assertEqual(save["op"], "voice.assistant.configure")
        self.assertEqual(save["args"], {
            **COMMON, "protocol": "voice_gateway_v1", "button_pin": 2, "record_seconds": 4,
            "username": "classroom", "device_id": "device.01", "audio": AUDIO,
        })
        self.assertEqual(status, {
            "enabled": True, "active": False, "state": "paused", "error": "", "physical_verified": False,
            "url": "https://voice.example", "protocol": "voice_gateway_v1", "button_pin": 2,
            "record_seconds": 4, "audio": AUDIO,
        })

    def test_status_uses_read_only_session_and_configure_checks_capability(self):
        with Robot(transport=assistant_wire(), heartbeat_interval=None, read_only=True) as robot:
            self.assertFalse(robot.ai.standalone_status()["enabled"])
            with self.assertRaises(UnsupportedCapability):
                robot.ai.configure_standalone(enabled=False)
            self.assertEqual([req["op"] for req in robot._transport.requests],
                             ["device.info", "voice.assistant.status"])

        wire = ScriptTransport()
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            with self.assertRaises(UnsupportedCapability):
                robot.ai.configure_standalone(**COMMON)
        self.assertEqual([req["op"] for req in wire.requests], ["device.info", "session.open", "session.close"])

    def test_status_does_not_change_a_program_recording(self):
        with Robot(transport=assistant_wire(), heartbeat_interval=None) as robot:
            robot.program.begin()
            self.assertEqual(robot.ai.standalone_status()["state"], "disabled")
            robot.led.off()
            self.assertEqual(robot.program.end().to_dict()["steps"], [{"op": "led.off", "args": {}}])

    def test_disabling_sends_only_switch(self):
        wire = assistant_wire()
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            self.assertFalse(robot.ai.configure_standalone(enabled=False)["enabled"])
        self.assertEqual(wire.requests[2]["args"], {"enabled": False})

    def test_openai_compatible_voice_pairing(self):
        wire = assistant_wire()
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            local_audio = robot.ai.configure_standalone(**COMMON, protocol="openai_compatible", model="chat-v1")
            remote_audio = robot.ai.configure_standalone(
                **COMMON, protocol="openai_compatible", model="chat-v1",
                speech_url="https://speech.example:8443/compatible-mode/v1/", speech_api_key="sample-speech-key",
                stt_model="asr/v2", tts_model="tts:v2", tts_voice="demo",
            )

        self.assertEqual(local_audio["url"], "https://voice.example/v1")
        self.assertEqual(local_audio["direct"]["speech_url"], "")
        self.assertEqual(wire.requests[2]["args"]["direct"]["speech_api_key"], "")
        self.assertEqual(wire.requests[3]["args"]["direct"], {
            "model": "chat-v1", "speech_url": "https://speech.example:8443/compatible-mode/v1",
            "speech_api_key": "sample-speech-key", "stt_model": "asr/v2", "tts_model": "tts:v2",
            "tts_voice": "demo", "auth_header": "Authorization", "prompt_field": "text", "reply_path": "answer",
        })
        self.assertNotIn("speech_api_key", remote_audio["direct"])

    def test_custom_json_keeps_exact_endpoint_and_allows_nested_reply_path(self):
        wire = assistant_wire()
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            status = robot.ai.configure_standalone(
                **{**COMMON, "url": "https://voice.example/respond/"},
                protocol="custom_json", speech_url="https://speech.example", speech_api_key="speech-key",
                auth_header="X-API-Key", prompt_field="question", reply_path="data.0.message",
            )
        self.assertEqual(status["url"], "https://voice.example/respond/")
        self.assertEqual(status["direct"]["speech_url"], "https://speech.example/v1")
        self.assertEqual(status["direct"]["reply_path"], "data.0.message")

    def test_invalid_profiles_are_not_sent(self):
        invalid_profiles = [
            {"url": "http://voice.example"},
            {"url": "https://user:secret@voice.example"},
            {"url": "https://voice.example?"},
            {"url": "https://voice.example:65536"},
            {"url": "https://[::1]"},
            {"api_key": "mixed key"},
            {"username": "用户名"},
            {"button_pin": 42},
            {"record_seconds": True},
            {"speech_url": "https://speech.example"},
            {"prompt_field": "question"},
            {"protocol": "openai_compatible"},
            {"protocol": "openai_compatible", "model": "chat", "speech_url": "https://speech.example"},
            {"protocol": "openai_compatible", "model": "chat", "url": "https://voice.example/v1/../chat"},
            {"protocol": "openai_compatible", "model": "chat", "url": "https://voice.example/v1//chat"},
            {"protocol": "custom_json", "speech_url": "https://speech.example",
             "speech_api_key": "sample-key", "reply_path": "answer..text"},
            {"protocol": "custom_json", "speech_url": "https://speech.example",
             "speech_api_key": "sample-key", "reply_path": "data.123456.answer"},
        ]
        wire = assistant_wire()
        with Robot(transport=wire, heartbeat_interval=None) as robot:
            for overrides in invalid_profiles:
                with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                    robot.ai.configure_standalone(**{**COMMON, **overrides})
        self.assertEqual([req["op"] for req in wire.requests], ["device.info", "session.open", "session.close"])

    def test_malformed_status_raises_protocol_error(self):
        wire = assistant_wire(readback={
            "enabled": False, "active": False, "state": "disabled", "error": "", "physical_verified": True,
        })
        with Robot(transport=wire, heartbeat_interval=None, read_only=True) as robot:
            with self.assertRaises(ProtocolError):
                robot.ai.standalone_status()


if __name__ == "__main__":
    unittest.main()
