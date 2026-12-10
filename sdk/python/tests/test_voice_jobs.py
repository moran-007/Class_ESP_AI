"""Resumable AI tasks and recording lifecycle against a local HTTP gateway."""

from email.message import Message
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from ai_robot import AudioClip, Robot, UnsupportedCapability, VoiceClient, VoiceError, VoiceReply
from test_audio import AudioWire
from test_sdk import ScriptTransport
from test_voice import JOB, PCM, PREFIX, gateway


def segment(index=0, text="第一段"):
    return {"index": index, "text": text, "byte_count": len(PCM), "sample_rate": 16000}


class VoiceJobTests(unittest.TestCase):
    def test_submit_then_resume_only_posts_once_and_can_use_another_client(self):
        with gateway(states=("generating",)) as (url, seen), patch("ai_robot.voice.sleep"):
            submitted = VoiceClient(url, "class-01", "test-token").submit_text("你好")
            self.assertEqual(submitted, JOB)
            self.assertEqual([path for path, _, _ in seen], [PREFIX + "/text-dialogue"])
            resumed = VoiceClient(url, "class-01", "test-token")
            self.assertEqual(resumed.get_job(submitted)["status"], "generating")
            reply = resumed.wait_job(submitted)
        self.assertEqual(reply.job_id, JOB)
        self.assertEqual(reply.answer_text, "回复内容")
        self.assertEqual([path for path, _, body in seen if body], [PREFIX + "/text-dialogue"])
        self.assertTrue(all(path == PREFIX + f"/jobs/{JOB}" for path, _, body in seen if not body))

    def test_submit_audio_keeps_pcm_format_and_returns_before_polling(self):
        with gateway() as (url, seen):
            voice = VoiceClient(url, "class-01", "test-token")
            self.assertEqual(voice.submit_audio(AudioClip(PCM)), JOB)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], PREFIX + "/dialogue")
        self.assertEqual(seen[0][2], PCM)
        self.assertEqual(seen[0][1]["Content-Type"], "audio/L16")

    def test_timeout_keeps_the_task_id_and_resuming_does_not_submit_again(self):
        now = [0.0]

        def time_passes(seconds):
            now[0] += seconds + 1

        with gateway(states=("generating",)) as (url, seen):
            voice = VoiceClient(url, "class-01", "test-token", timeout=1)
            with (patch("ai_robot.voice.monotonic", side_effect=lambda: now[0]),
                  patch("ai_robot.voice.sleep", side_effect=time_passes)):
                with self.assertRaises(VoiceError) as failure:
                    voice.ask("你好")
            self.assertEqual(failure.exception.code, "timeout")
            self.assertEqual(failure.exception.job_id, JOB)
            reply = voice.wait_job(failure.exception.job_id)
        self.assertEqual(reply.answer_text, "回复内容")
        self.assertEqual(sum(path.endswith("/text-dialogue") for path, _, _ in seen), 1)

    def test_invalid_inputs_and_task_paths_are_rejected_without_network(self):
        with gateway() as (url, seen):
            voice = VoiceClient(url, "class-01", "test-token")
            for text in ("", "  ", 1, "a" * 8001):
                with self.subTest(text_type=type(text).__name__), self.assertRaises(ValueError):
                    voice.submit_text(text)
            with self.assertRaises(ValueError):
                voice.submit_audio(PCM)
            for identifier in ("../audio", "A" * 32, "b" * 31, 1, None):
                for operation in (voice.get_job, voice.wait_job):
                    with self.subTest(identifier=identifier, operation=operation.__name__), self.assertRaises(ValueError):
                        operation(identifier)
            for after in (-2, True, 0.0, "0"):
                with self.subTest(after=after), self.assertRaises(ValueError):
                    voice.wait_job(JOB, after_segment=after)
            self.assertEqual(seen, [])

    def test_get_job_validates_task_identity_and_status(self):
        for override in ({"job_id": "b" * 32}, {"status": "unknown"}):
            with self.subTest(override=override), gateway(job_overrides=override) as (url, seen):
                with self.assertRaises(VoiceError) as failure:
                    VoiceClient(url, "class-01", "test-token").get_job(JOB)
                self.assertEqual(failure.exception.code, "protocol_error")
                self.assertEqual(failure.exception.job_id, JOB)
                self.assertEqual(len(seen), 1)

    def test_failed_job_can_be_inspected_but_waiting_preserves_failure_and_id(self):
        with gateway(job_error="provider failed test-token") as (url, seen):
            voice = VoiceClient(url, "class-01", "test-token")
            self.assertEqual(voice.get_job(JOB)["status"], "failed")
            with self.assertRaises(VoiceError) as failure:
                voice.wait_job(JOB)
        self.assertEqual(failure.exception.code, "job_failed")
        self.assertEqual(failure.exception.job_id, JOB)
        self.assertNotIn("test-token", str(failure.exception))
        self.assertTrue(all(not body for _, _, body in seen))

    def test_job_snapshot_omits_raw_provider_error_and_unrecognized_fields(self):
        overrides = {"poll_url": "https://example.invalid/test-token",
                     "credentials": {"token": "test-token"}}
        for detail in ("provider failed test-token", "余额不足 test-token"):
            with self.subTest(detail=detail), gateway(job_error=detail, job_overrides=overrides) as (url, seen):
                job = VoiceClient(url, "class-01", "test-token").get_job(JOB)
                self.assertEqual(job["status"], "failed")
                self.assertTrue(job["error"])
                self.assertNotIn("test-token", str(job))
                self.assertNotIn("poll_url", job)
                self.assertNotIn("credentials", job)
                self.assertEqual(len(seen), 1)

    def test_job_snapshot_rejects_invalid_text_and_segment_count(self):
        cases = ({"recognized_text": None}, {"recognized_text": 1},
                 {"answer_text": None}, {"answer_text": "  "},
                 {"segment_count": True}, {"segment_count": -1}, {"segment_count": None})
        for override in cases:
            with self.subTest(override=override), gateway(job_overrides=override) as (url, seen):
                with self.assertRaises(VoiceError) as failure:
                    VoiceClient(url, "class-01", "test-token").get_job(JOB)
                self.assertEqual(failure.exception.code, "protocol_error")
                self.assertEqual(failure.exception.job_id, JOB)
                self.assertEqual(len(seen), 1)

    def test_incomplete_job_snapshot_may_have_empty_text(self):
        with gateway(states=("queued",), job_overrides={"recognized_text": "", "answer_text": ""}) as (url, _):
            job = VoiceClient(url, "class-01", "test-token").get_job(JOB)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["answer_text"], "")
        self.assertIsNone(job["error"])

    def test_error_before_acceptance_has_no_job_id(self):
        with gateway(failure="unauthorized") as (url, seen):
            with self.assertRaises(VoiceError) as failure:
                VoiceClient(url, "class-01", "test-token").submit_text("你好")
        self.assertEqual(failure.exception.code, "invalid_credentials")
        self.assertIsNone(failure.exception.job_id)
        self.assertEqual(len(seen), 1)

    def test_missing_credentials_for_existing_task_keep_its_id_without_network(self):
        with gateway() as (url, seen):
            voice = VoiceClient(url, "class-01")
            for operation in (voice.get_job, voice.wait_job):
                with self.subTest(operation=operation.__name__), self.assertRaises(VoiceError) as failure:
                    operation(JOB)
                self.assertEqual(failure.exception.job_id, JOB)
                self.assertIn("Token", str(failure.exception))
            self.assertEqual(seen, [])

    def test_cancellation_while_reading_rate_limit_error_stops_reads_and_preserves_code(self):
        cancelled = Event()
        voice = VoiceClient("https://example.invalid", "class-01", "test-token")
        headers = Message()
        headers["Content-Type"] = "application/json"
        rejected = HTTPError("https://example.invalid", 429, "Limit", headers, None)

        def first_error_chunk(*args):
            cancelled.set()
            return b'{"detail":'

        with (patch.object(voice._opener, "open", side_effect=rejected) as opened,
              patch.object(rejected, "read1", create=True, side_effect=first_error_chunk) as read_chunk):
            with self.assertRaises(VoiceError) as failure:
                voice.wait_job(JOB, cancel_event=cancelled)
        self.assertEqual(failure.exception.code, "cancelled")
        self.assertEqual(failure.exception.job_id, JOB)
        opened.assert_called_once()
        read_chunk.assert_called_once()

    def test_cancellation_during_error_eof_or_read_failure_keeps_cancelled_code(self):
        for ending in ("eof", "timeout"):
            with self.subTest(ending=ending):
                cancelled = Event()
                voice = VoiceClient("https://example.invalid", "class-01", "test-token")
                headers = Message()
                headers["Content-Type"] = "application/json"
                rejected = HTTPError("https://example.invalid", 429, "Limit", headers, None)
                chunks = 0

                def read_error_chunk(*args):
                    nonlocal chunks
                    chunks += 1
                    if chunks == 1:
                        return b'{"detail":"rate limit"}'
                    cancelled.set()
                    if ending == "timeout":
                        raise TimeoutError("synthetic read failure")
                    return b""

                with (patch.object(voice._opener, "open", side_effect=rejected),
                      patch.object(rejected, "read1", create=True, side_effect=read_error_chunk)):
                    with self.assertRaises(VoiceError) as failure:
                        voice.wait_job(JOB, cancel_event=cancelled)
                self.assertEqual(failure.exception.code, "cancelled")
                self.assertEqual(failure.exception.job_id, JOB)
                self.assertEqual(chunks, 2)

    def test_wait_can_resume_after_a_processed_segment_without_replaying_it(self):
        frames = (("completed", [segment(1, "第二段")]),)
        with gateway(segments=frames, segment_count=2) as (url, seen):
            received = []
            reply = VoiceClient(url, "class-01", "test-token").wait_job(
                JOB, after_segment=0, on_segment=lambda *items: received.append(items))
        self.assertEqual(reply.job_id, JOB)
        self.assertEqual(received, [(1, "第二段", AudioClip(PCM))])
        self.assertEqual([path for path, _, _ in seen], [
            PREFIX + f"/jobs/{JOB}/segments?after=0", PREFIX + f"/jobs/{JOB}/segments/1/audio",
            PREFIX + f"/jobs/{JOB}"])

    def test_resume_at_completed_last_segment_needs_no_audio_download(self):
        with gateway(segment_count=2) as (url, seen):
            received = []
            reply = VoiceClient(url, "class-01", "test-token").wait_job(
                JOB, after_segment=1, on_segment=lambda *items: received.append(items))
        self.assertEqual(reply.answer_text, "回复内容")
        self.assertEqual(received, [])
        self.assertEqual([path for path, _, _ in seen], [
            PREFIX + f"/jobs/{JOB}/segments?after=1", PREFIX + f"/jobs/{JOB}"])

    def test_text_segments_must_match_completed_count(self):
        with gateway(segments=(("completed", [{"index": 0, "text": "第一段"}]),), segment_count=2) as (url, _):
            received = []
            with self.assertRaises(VoiceError) as failure:
                VoiceClient(url, "class-01", "test-token").ask("你好", on_text=received.append)
        self.assertEqual(received, ["第一段"])
        self.assertEqual(failure.exception.code, "protocol_error")
        self.assertEqual(failure.exception.job_id, JOB)

    def test_text_request_can_receive_text_and_audio_segments_before_completion(self):
        frames = (("generating", [segment()]), ("completed", [segment(1, "第二段")]))
        with gateway(segments=frames) as (url, seen), patch("ai_robot.voice.sleep"):
            text, audio = [], []
            reply = VoiceClient(url, "class-01", "test-token").ask(
                "你好", on_text=text.append, on_segment=lambda *items: audio.append(items))
        self.assertEqual(text, ["第一段", "第二段"])
        self.assertEqual(audio, [(0, "第一段", AudioClip(PCM)), (1, "第二段", AudioClip(PCM))])
        self.assertIsNone(reply.audio)
        self.assertFalse(any(path == PREFIX + f"/jobs/{JOB}/audio" for path, _, _ in seen))
        self.assertEqual(sum(path.endswith("/text-dialogue") for path, _, _ in seen), 1)

    def test_dialogue_can_deliver_text_without_downloading_audio(self):
        with gateway(segments=(("completed", [{"index": 0, "text": "第一段"}]),)) as (url, seen):
            received = []
            reply = VoiceClient(url, "class-01", "test-token").dialogue(
                AudioClip(PCM), audio=False, on_text=received.append)
        self.assertEqual(received, ["第一段"])
        self.assertIsNone(reply.audio)
        self.assertFalse(any(path.endswith("/audio") for path, _, _ in seen))

    def test_time_spent_in_text_callback_does_not_consume_gateway_budget(self):
        now = [0.0]

        def process_text(text):
            now[0] += 30

        with (gateway(segments=(("completed", [{"index": 0, "text": "第一段"}]),)) as (url, _),
              patch("ai_robot.voice.monotonic", side_effect=lambda: now[0])):
            reply = VoiceClient(url, "class-01", "test-token", timeout=1).ask("你好", on_text=process_text)
        self.assertEqual(reply.answer_text, "回复内容")

    def test_pre_cancelled_submission_and_wait_make_no_network_request(self):
        cancelled = Event()
        cancelled.set()
        with gateway() as (url, seen):
            voice = VoiceClient(url, "class-01", "test-token")
            for operation, arguments, expected_id in (
                (voice.ask, ("你好",), None),
                (voice.dialogue, (AudioClip(PCM),), None),
                (voice.wait_job, (JOB,), JOB),
            ):
                with self.subTest(operation=operation.__name__), self.assertRaises(VoiceError) as failure:
                    operation(*arguments, cancel_event=cancelled)
                self.assertEqual(failure.exception.code, "cancelled")
                self.assertEqual(failure.exception.job_id, expected_id)
            self.assertEqual(seen, [])

    def test_cancellation_received_during_poll_prevents_callbacks_and_downloads(self):
        cancelled = Event()
        with gateway(segments=(("completed", [segment()]),), on_get=lambda _: cancelled.set()) as (url, seen):
            received = []
            voice = VoiceClient(url, "class-01", "test-token")
            with self.assertRaises(VoiceError) as failure:
                voice.wait_job(JOB, cancel_event=cancelled, on_text=received.append,
                               on_segment=lambda *items: received.append(items))
        self.assertEqual(failure.exception.code, "cancelled")
        self.assertEqual(failure.exception.job_id, JOB)
        self.assertEqual(received, [])
        self.assertEqual([path for path, _, _ in seen], [PREFIX + f"/jobs/{JOB}/segments?after=-1"])

    def test_cancelled_after_text_callback_does_not_download_that_segment(self):
        cancelled = Event()
        with gateway(segments=(("completed", [segment()]),)) as (url, seen):
            audio = []
            with self.assertRaises(VoiceError) as failure:
                VoiceClient(url, "class-01", "test-token").wait_job(
                    JOB, cancel_event=cancelled, on_text=lambda _: cancelled.set(),
                    on_segment=lambda *items: audio.append(items))
        self.assertEqual(failure.exception.code, "cancelled")
        self.assertEqual(audio, [])
        self.assertFalse(any(path.endswith("/audio") for path, _, _ in seen))

    def test_invalid_callbacks_are_rejected_before_submitting(self):
        with gateway() as (url, seen):
            voice = VoiceClient(url, "class-01", "test-token")
            for option in ({"on_text": 1}, {"on_segment": 1}, {"cancel_event": True}):
                with self.subTest(option=option), self.assertRaises(ValueError):
                    voice.ask("你好", **option)
            self.assertEqual(seen, [])

    def test_robot_exposes_the_same_task_and_segment_operations(self):
        with gateway(segments=(("completed", [segment()]),)) as (url, seen):
            with Robot(transport=ScriptTransport(), heartbeat_interval=None) as robot:
                robot.ai.set(url, "class-01", "test-token")
                job = robot.ai.submit_text("你好")
                self.assertEqual(robot.ai.get_job(job)["job_id"], job)
                received = []
                reply = robot.ai.wait_job(job, on_segment=lambda *items: received.append(items))
                self.assertEqual(reply.job_id, job)
                self.assertEqual(received, [(0, "第一段", AudioClip(PCM))])
                self.assertEqual(robot.ai.submit_audio(AudioClip(PCM)), JOB)
        self.assertEqual(sum(bool(body) for _, _, body in seen), 2)


class VoiceRecordingLifecycleTests(unittest.TestCase):
    def configured_robot(self, url, *, output=True):
        wire = AudioWire()
        robot = Robot(transport=wire, heartbeat_interval=None)
        self.addCleanup(robot.close)
        robot.ai.set(url, "class-01", "test-token")
        robot.audio.set(dout=40 if output else -1, sd=39 if output else -1)
        robot.start()
        if not output:
            robot._info["capabilities"]["audio_out"] = False
        return robot, wire

    def test_cancel_recording_waits_for_capture_release_and_permits_next_round(self):
        with gateway() as (url, seen):
            robot, _ = self.configured_robot(url)
            started, released = Event(), Event()

            def capture(keep_recording, **kwargs):
                started.set()
                while keep_recording():
                    released.wait(.005)
                released.set()
                return AudioClip(PCM)

            with patch.object(robot.audio, "record_while", side_effect=capture):
                self.assertFalse(robot.ai.cancel_recording())
                robot.ai.start_recording()
                self.assertTrue(started.wait(2))
                self.assertTrue(robot.ai.cancel_recording())
                self.assertTrue(released.is_set())
                self.assertFalse(robot.ai.cancel_recording())
            with patch.object(robot.audio, "record_while", return_value=AudioClip(PCM)):
                robot.ai.start_recording()
                self.assertTrue(robot.ai.cancel_recording())
            self.assertEqual(seen, [])

    def test_capture_failure_on_cancel_still_releases_the_recording_slot(self):
        with gateway() as (url, seen):
            robot, _ = self.configured_robot(url)
            failed = Event()

            def capture(*args, **kwargs):
                failed.set()
                raise OSError("microphone failed")

            with patch.object(robot.audio, "record_while", side_effect=capture):
                robot.ai.start_recording()
                self.assertTrue(failed.wait(2))
                with self.assertRaisesRegex(OSError, "microphone failed"):
                    robot.ai.cancel_recording()
            with patch.object(robot.audio, "record_while", return_value=AudioClip(PCM)):
                robot.ai.start_recording()
                self.assertTrue(robot.ai.cancel_recording())
            self.assertEqual(seen, [])

    def test_cancelling_keeps_recording_slot_busy_until_capture_cleanup_finishes(self):
        with gateway() as (url, seen):
            robot, _ = self.configured_robot(url)
            started, cleanup_started, cleanup_release = Event(), Event(), Event()
            cancelled, failures = [], []

            def capture(keep_recording, **kwargs):
                started.set()
                while keep_recording():
                    cleanup_release.wait(.005)
                cleanup_started.set()
                cleanup_release.wait(2)
                return AudioClip(PCM)

            def cancel():
                try:
                    cancelled.append(robot.ai.cancel_recording())
                except BaseException as failure:
                    failures.append(failure)

            with patch.object(robot.audio, "record_while", side_effect=capture):
                robot.ai.start_recording()
                self.assertTrue(started.wait(2))
                worker = Thread(target=cancel)
                worker.start()
                try:
                    self.assertTrue(cleanup_started.wait(2))
                    with self.assertRaises(VoiceError) as failure:
                        robot.ai.start_recording()
                    self.assertEqual(failure.exception.code, "recording_busy")
                    self.assertTrue(worker.is_alive())
                finally:
                    cleanup_release.set()
                    worker.join(2)
                self.assertFalse(worker.is_alive())
            self.assertEqual(cancelled, [True])
            self.assertEqual(failures, [])
            with patch.object(robot.audio, "record_while", return_value=AudioClip(PCM)):
                robot.ai.start_recording()
                self.assertTrue(robot.ai.cancel_recording())
            self.assertEqual(seen, [])

    def test_cancel_recording_rejects_a_finish_that_has_already_started(self):
        entered, finishing, release = Event(), Event(), Event()
        failures = []
        with gateway() as (url, seen):
            robot, _ = self.configured_robot(url)

            def capture(keep_recording, **kwargs):
                entered.set()
                while keep_recording():
                    release.wait(.005)
                finishing.set()
                release.wait(2)
                return AudioClip(PCM)

            def finish():
                try:
                    robot.ai.finish_recording(progress=False)
                except BaseException as failure:
                    failures.append(failure)

            with patch.object(robot.audio, "record_while", side_effect=capture):
                robot.ai.start_recording()
                self.assertTrue(entered.wait(2))
                worker = Thread(target=finish)
                worker.start()
                try:
                    self.assertTrue(finishing.wait(2))
                    with self.assertRaises(VoiceError) as failure:
                        robot.ai.cancel_recording()
                    self.assertEqual(failure.exception.code, "recording_busy")
                finally:
                    release.set()
                    worker.join(2)
                self.assertFalse(worker.is_alive())
            self.assertEqual(failures, [])
            self.assertEqual(seen, [])  # short capture was discarded

    def test_recording_without_speaker_can_finish_as_text_only(self):
        clip = AudioClip(b"\0\0" * 4000)
        frames = (("completed", [{"index": 0, "text": "第一段"}]),)
        with gateway(segments=frames) as (url, seen):
            robot, wire = self.configured_robot(url, output=False)
            received = []
            with patch.object(robot.audio, "record_while", return_value=clip):
                robot.ai.start_recording(play=False)
                reply = robot.ai.finish_recording(play=False, progress=False, on_text=received.append)
            self.assertEqual(received, ["第一段"])
            self.assertEqual(reply.recognized_text, "识别结果")
            self.assertIsNone(reply.audio)
            self.assertFalse(any(request["op"].startswith("audio.play") for request in wire.requests))
            self.assertFalse(any(path.endswith("/audio") for path, _, _ in seen))

    def test_finish_can_receive_segments_without_playing_them(self):
        clip = AudioClip(b"\0\0" * 4000)
        with gateway(segments=(("completed", [segment()]),)) as (url, _):
            robot, wire = self.configured_robot(url, output=False)
            received = []
            with patch.object(robot.audio, "record_while", return_value=clip):
                robot.ai.start_recording(play=False)
                reply = robot.ai.finish_recording(play=False, progress=False,
                                                 on_segment=lambda *items: received.append(items))
            self.assertIsNone(reply.audio)
            self.assertEqual(received, [(0, "第一段", AudioClip(PCM))])
            self.assertFalse(any(request["op"].startswith("audio.play") for request in wire.requests))

    def test_finish_playback_requires_speaker_before_submitting_and_releases_capture(self):
        clip = AudioClip(b"\0\0" * 4000)
        with gateway() as (url, seen):
            robot, _ = self.configured_robot(url, output=False)
            with patch.object(robot.audio, "record_while", return_value=clip):
                robot.ai.start_recording(play=False)
                with self.assertRaises(UnsupportedCapability):
                    robot.ai.finish_recording(play=True, progress=False)
                self.assertFalse(robot.ai.cancel_recording())
                robot.ai.start_recording(play=False)
                self.assertTrue(robot.ai.cancel_recording())
            self.assertEqual(seen, [])

    def test_talk_stream_plays_segments_without_fetching_merged_audio(self):
        frames = (("generating", [segment()]), ("completed", [segment(1, "第二段")]))
        with gateway(segments=frames) as (url, seen), patch("ai_robot.voice.sleep"):
            robot, wire = self.configured_robot(url)
            received = []
            with patch.object(robot.audio, "record", return_value=AudioClip(b"\0\0" * 4000)):
                reply = robot.ai.talk(stream=True, on_text=received.append)
            self.assertEqual(received, ["第一段", "第二段"])
            self.assertIsNone(reply.audio)
            self.assertEqual(sum(request["op"] == "audio.play.begin" for request in wire.requests), 2)
            self.assertFalse(any(path == PREFIX + f"/jobs/{JOB}/audio" for path, _, _ in seen))

    def test_talk_cancelled_after_dialogue_keeps_job_id_and_does_not_play(self):
        cancelled = Event()
        with gateway() as (url, seen):
            robot, wire = self.configured_robot(url)

            def reply_then_cancel(*args, **kwargs):
                cancelled.set()
                return VoiceReply(JOB, "识别结果", "回复内容", AudioClip(PCM))

            with (patch.object(robot.audio, "record", return_value=AudioClip(b"\0\0" * 4000)),
                  patch.object(robot.ai._configured(), "dialogue", side_effect=reply_then_cancel)):
                with self.assertRaises(VoiceError) as failure:
                    robot.ai.talk(cancel_event=cancelled)
            self.assertEqual(failure.exception.code, "cancelled")
            self.assertEqual(failure.exception.job_id, JOB)
            self.assertFalse(any(request["op"].startswith("audio.play") for request in wire.requests))
            self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()
