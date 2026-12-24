import unittest
from unittest.mock import patch

from ai_robot.perception import Frame
from ai_robot.vision_gate import VisionGate


def _sample(frame_id, *, label="banana", source="camera:1", captured_at=10.0):
    frame = Frame(bytes(3), 1, 1, "rgb24", frame_id, source, captured_at)
    result = {"accepted": True, "static": False, "label": label, "frame_id": frame_id,
              "source": source, "captured_at": captured_at}
    return frame, result


class VisionGateTests(unittest.TestCase):
    def setUp(self):
        self.clock = patch("ai_robot.vision_gate.monotonic", return_value=10.5)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_requires_distinct_consecutive_matching_labels(self):
        gate = VisionGate({"banana": "yellow", "orange": "red"})
        self.assertIsNone(gate.update(*_sample("1")))
        self.assertIsNone(gate.update(*_sample("2", label="orange")))
        self.assertIsNone(gate.update(*_sample("3", label="orange")))
        self.assertEqual(gate.update(*_sample("4", label="orange")), "red")
        self.assertIsNone(gate.update(*_sample("4", label="orange", captured_at=10.1)))
        self.assertIsNone(gate.update(*_sample("2", label="orange", captured_at=10.2)))
        self.assertIsNone(gate.update(*_sample("5", label="orange", captured_at=10.3)))

    def test_source_change_and_reset_clear_candidates(self):
        gate = VisionGate({"banana": "yellow"}, stable_frames=2)
        self.assertIsNone(gate.update(*_sample("1")))
        self.assertIsNone(gate.update(*_sample("1", source="camera:2")))
        self.assertEqual(gate.update(*_sample("2", source="camera:2")), "yellow")
        gate.reset()
        self.assertIsNone(gate.update(*_sample("1", source="camera:2")))

    def test_rejects_bad_result_without_permitting_same_frame_retry(self):
        for bad in ({"accepted": 1}, {"static": True}, {"frame_id": "old"},
                    {"source": "other"}, {"captured_at": 10.1}, {"label": "unmapped"},
                    {"label": []}):
            with self.subTest(bad=bad):
                gate = VisionGate({"banana": "yellow"}, stable_frames=2)
                self.assertIsNone(gate.update(*_sample("1")))
                frame, result = _sample("2")
                self.assertIsNone(gate.update(frame, {**result, **bad}))
                self.assertIsNone(gate.update(frame, result))
                self.assertIsNone(gate.update(*_sample("3")))
                self.assertEqual(gate.update(*_sample("4")), "yellow")

    def test_rejects_old_future_and_out_of_order_frames(self):
        gate = VisionGate({"banana": "yellow"}, stable_frames=2)
        self.assertIsNone(gate.update(*_sample("1", captured_at=9.4)))
        self.assertIsNone(gate.update(*_sample("2", captured_at=11.0)))
        self.assertIsNone(gate.update(*_sample("3", captured_at=10.4)))
        self.assertIsNone(gate.update(*_sample("4", captured_at=10.2)))
        self.assertIsNone(gate.update(*_sample("5", captured_at=10.5)))
        self.assertEqual(gate.update(*_sample("6", captured_at=10.5)), "yellow")

    def test_expired_candidates_do_not_feed_a_later_streak(self):
        gate = VisionGate({"banana": "yellow"}, stable_frames=2)
        self.assertIsNone(gate.update(*_sample("1")))
        self.now.return_value = 11.2
        self.assertIsNone(gate.update(*_sample("2", captured_at=11.1)))
        self.assertEqual(gate.update(*_sample("3", captured_at=11.2)), "yellow")

    def test_bounded_identity_history_fails_closed_until_reset(self):
        gate = VisionGate({"banana": "yellow"}, stable_frames=2)
        for frame_no in range(1024):
            self.assertEqual(gate.update(*_sample(str(frame_no))), "yellow" if frame_no else None)
        self.assertIsNone(gate.update(*_sample("new")))
        gate.reset()
        self.assertIsNone(gate.update(*_sample("0")))
        self.assertEqual(gate.update(*_sample("1")), "yellow")

    def test_validates_and_copies_explicit_mapping(self):
        for mapping, options in (({}, {}), ({"": "yellow"}, {}), ({"banana": None}, {}),
                                 ({"banana": "yellow"}, {"stable_frames": True}),
                                 ({"banana": "yellow"}, {"stable_frames": 1}),
                                 ({"banana": "yellow"}, {"max_age": float("inf")})):
            with self.subTest(mapping=mapping, options=options), self.assertRaises(ValueError):
                VisionGate(mapping, **options)
        mapping = {"banana": "yellow"}
        gate = VisionGate(mapping, stable_frames=2)
        mapping["banana"] = "green"
        self.assertIsNone(gate.update(*_sample("1")))
        self.assertEqual(gate.update(*_sample("2")), "yellow")
