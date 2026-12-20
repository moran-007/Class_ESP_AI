"""Computer-side classification, hand gestures and color for live CAM frames."""
from .perception import Frame
from .vision import Vision, _fresh, _threshold


_HUES = (
    (0, 10, "red", "红色"), (10, 22, "orange", "橙色"), (22, 34, "yellow", "黄色"),
    (34, 83, "green", "绿色"), (83, 100, "cyan", "青色"), (100, 132, "blue", "蓝色"),
    (132, 160, "purple", "紫色"), (160, 170, "pink", "粉色"), (170, 180, "red", "红色"),
)


def _dominant_color(frame):
    if frame.pixel_format == "gray8":
        return None
    try:
        import cv2
        import numpy as np
    except ImportError as error:
        raise RuntimeError("颜色识别需要 SDK 的 OpenCV 和 NumPy 依赖") from error
    image = np.frombuffer(frame.pixels, dtype=np.uint8).reshape(frame.height, frame.width, 3)
    x, y = frame.width // 4, frame.height // 4
    roi = image[y:frame.height-y, x:frame.width-x]
    conversion = cv2.COLOR_RGB2HSV if frame.pixel_format == "rgb24" else cv2.COLOR_BGR2HSV
    hue, saturation, value = cv2.split(cv2.cvtColor(roi, conversion))
    colored = hue[(saturation >= 80) & (value >= 45)]
    minimum_area = 0.35 * hue.size
    if colored.size < minimum_area:
        return None
    histogram = np.bincount(colored, minlength=180)
    areas = {}
    for lower, upper, label, name in _HUES:
        previous, _ = areas.get(label, (0, name))
        areas[label] = (previous + int(histogram[lower:upper].sum()), name)
    label, (area, name) = max(areas.items(), key=lambda item: item[1][0])
    if area < minimum_area or area < 0.6 * colored.size:
        return None
    return {"label": label, "name": name, "coverage": area / hue.size}


def _result(source, frame_id, status, reason="", *, object_result=None, pose=None, color=None):
    return {
        "schema_version": 1, "source": source, "frame_id": frame_id,
        "status": status, "reason": reason,
        "object": object_result, "pose": pose, "color": color, "physical_verified": False,
    }


class BoardVision:
    """Stabilize compact JSON-compatible results across distinct live frames."""

    def __init__(self, *, mode="object", image_model=None, model_dir=None, min_score=.65, stable_frames=3):
        if mode not in ("object", "gesture", "pose", "color"):
            raise ValueError("mode 须为 object、gesture、pose 或 color")
        if mode == "pose" and image_model is None:
            raise ValueError("pose 模式须提供带朝向标签的课堂 NPZ 图像模型")
        if mode in ("gesture", "color") and image_model is not None:
            raise ValueError("image_model 只适用于 object 或 pose 模式")
        if type(stable_frames) is not int or not 1 <= stable_frames <= 9:
            raise ValueError("stable_frames 须为 1～9 的整数")
        self.mode = mode
        self._threshold = _threshold(min_score)
        self._stable_frames = stable_frames
        self._vision = None if mode == "color" else Vision(model_dir=model_dir, image_model=image_model)
        self._closed = False
        self._source = None
        self._last_frame = None
        self._counts = {}

    def _stable_detection(self, field, detection):
        if detection is None:
            self._counts.pop(field, None)
            return None
        label = detection["label"]
        previous, count = self._counts.get(field, (None, 0))
        count = min(count + 1, self._stable_frames) if label == previous else 1
        self._counts[field] = (label, count)
        return detection if count >= self._stable_frames else None

    def _recognize_model(self, frame):
        if self._vision is None:
            return None, ""
        if self.mode == "gesture":
            classified = self._vision.gesture_frame(frame, min_score=self._threshold)
        else:
            classified = self._vision.image(frame, min_score=self._threshold)
        with classified["image"]:
            if not classified["accepted"]:
                return None, classified["reason"]
            result = {key: classified[key] for key in ("label", "name", "model_id", "score", "score_kind")}
            if self.mode != "object":
                result["kind"] = "hand_gesture" if self.mode == "gesture" else "orientation"
            return result, ""

    def recognize(self, frame: Frame) -> dict:
        """Return one compact observation. Models use the same frame as color."""
        if self._closed:
            raise RuntimeError("BoardVision 已关闭")
        if not isinstance(frame, Frame):
            raise ValueError("recognize 须传入 SDK Frame")
        identity = (frame.frame_id, frame.captured_at)
        if (frame.source != self._source or
                (self._last_frame is not None and frame.captured_at - self._last_frame[1] > 1.5)):
            self._counts.clear()
            self._last_frame = None
        self._source = frame.source
        if not _fresh(frame.captured_at):
            self._counts.clear()
            return _result(frame.source, frame.frame_id, "stale", "stale_frame")
        if identity == self._last_frame:
            return _result(frame.source, frame.frame_id, "waiting", "duplicate_frame")
        self._last_frame = identity

        model, reason = self._recognize_model(frame)
        color = _dominant_color(frame)
        if not _fresh(frame.captured_at):
            self._counts.clear()
            return _result(frame.source, frame.frame_id, "stale", "stale_frame")
        stable_model = self._stable_detection("model", model)
        stable_color = self._stable_detection("color", color)
        if stable_model is None and stable_color is None:
            if model is not None or color is not None:
                return _result(frame.source, frame.frame_id, "waiting", "unstable")
            return _result(frame.source, frame.frame_id, "no_detection", reason or "no_dominant_color")
        return _result(
            frame.source, frame.frame_id, "ok",
            object_result=stable_model if self.mode == "object" else None,
            pose=stable_model if self.mode in ("gesture", "pose") else None,
            color=stable_color,
        )

    def unavailable(self, source, reason="no_recent_frame") -> dict:
        """Clear all candidates after loss of the source and report it as offline."""
        self._source = self._last_frame = None
        self._counts.clear()
        return _result(source, None, "offline", reason)

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._vision is not None:
            self._vision.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
