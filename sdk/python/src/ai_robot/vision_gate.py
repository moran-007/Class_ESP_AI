"""Deterministic decision gate for local Vision results."""
from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from time import monotonic

from .perception import Frame

_MAX_TRACKED_FRAMES = 1024


class VisionGate:
    """Yield only an explicitly mapped value for two or three fresh live frames.

    Submit the original Frame and its Vision.image() result. A rejection breaks
    the streak. Frame IDs are used only once per source epoch. Call reset()
    when the source stops or restarts. After 1024 distinct frames in one epoch
    the gate declines further decisions until reset or a source change.
    """

    def __init__(self, label_map: Mapping[str, str], *, stable_frames: int = 3,
                 max_age: float = 1.0):
        if not isinstance(label_map, Mapping) or not label_map or any(
            not isinstance(label, str) or not label.strip()
            or not isinstance(value, str) or not value.strip()
            for label, value in label_map.items()
        ):
            raise ValueError("label_map 须是非空的标签与反馈值映射")
        if type(stable_frames) is not int or stable_frames not in (2, 3):
            raise ValueError("stable_frames 须为整数 2 或 3")
        if type(max_age) not in (int, float) or not 0 < max_age < float("inf"):
            raise ValueError("max_age 须为正的有限秒数")

        self._label_map = dict(label_map)
        self._stable_frames = stable_frames
        self._max_age = max_age
        self._evidence: deque[float] = deque(maxlen=stable_frames)
        self._seen: set[str] = set()
        self.reset()

    def reset(self) -> None:
        """Discard the current source, frame identities and candidate streak."""
        self._source: str | None = None
        self._latest_capture = -1.0
        self._seen.clear()
        self._evidence.clear()
        self._label: str | None = None

    def _mapped_label(self, frame: Frame, result: Mapping[str, object] | None, now: float) -> str | None:
        if not 0 <= now - frame.captured_at <= self._max_age or frame.captured_at < self._latest_capture:
            return None
        self._latest_capture = frame.captured_at
        if not isinstance(result, Mapping):
            return None
        captured_at = result.get("captured_at")
        label = result.get("label")
        if (result.get("accepted") is not True or result.get("static") is not False
                or result.get("source") != frame.source or result.get("frame_id") != frame.frame_id
                or type(captured_at) not in (int, float) or captured_at != frame.captured_at
                or not isinstance(label, str) or label not in self._label_map):
            return None
        return label

    def update(self, frame: Frame, result: Mapping[str, object] | None) -> str | None:
        """Return a mapped string for fresh stable evidence or None for off."""
        if not isinstance(frame, Frame):
            self._evidence.clear()
            return None
        if frame.source != self._source:
            self.reset()
            self._source = frame.source
        if frame.frame_id in self._seen or len(self._seen) >= _MAX_TRACKED_FRAMES:
            self._evidence.clear()
            return None
        self._seen.add(frame.frame_id)

        now = monotonic()
        label = self._mapped_label(frame, result, now)
        if label != self._label or label is None:
            self._evidence.clear()
            self._label = label
        if label is None:
            return None
        while self._evidence and now - self._evidence[0] > self._max_age:
            self._evidence.popleft()
        self._evidence.append(frame.captured_at)
        if len(self._evidence) < self._stable_frames:
            return None
        return self._label_map[label]
