"""Local Python recognition functions, independent of Robot and GUI controls.

Construction/import does not open a camera, load a model, or access the network.
Returned ``image`` objects are independent Pillow RGB images owned by the caller.
Use one Vision context for repeated calls; convenience functions close resources
after one call. A Vision instance is intended for one calling thread.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import sys
from time import monotonic
import uuid
import warnings

from .perception import Frame
from .vision_models import model_directory, pretrained_bytes

MAX_MODEL_BYTES = 32 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
GESTURE_NAMES = {
    'Closed_Fist': '握拳', 'Open_Palm': '张开手掌', 'Pointing_Up': '食指向上',
    'Thumb_Down': '拇指向下', 'Thumb_Up': '点赞', 'Victory': '胜利手势',
    'ILoveYou': '我爱你手势',
}


def _threshold(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('min_score须为0～1有限数值')
    return value


def _framework():
    try:
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
    except ImportError as error:
        raise RuntimeError('识别需要可选MediaPipe、NumPy、Pillow及OpenCV依赖') from error
    return mp, python, vision


def _decision(label=None, score=None, *, candidate=None, reason='', candidates=(), points=None):
    return dict(label=label, name=GESTURE_NAMES.get(label, label), candidate=candidate,
                score=score, accepted=label is not None, reason=reason,
                candidates=list(candidates), points=points, score_kind='model_score')


def _image_decision(result, minimum):
    heads = result.classifications
    categories = heads[0].categories if heads else []
    candidates = []
    for category in categories:
        label, score = category.category_name, category.score
        if (not isinstance(label, str) or not label.strip() or len(label) > 256
                or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in label)):
            raise ValueError('分类器返回无效类名')
        try: label.encode('utf-8')
        except UnicodeError as error: raise ValueError('分类器类名不是有效UTF-8') from error
        if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError('分类器返回无效分数')
        candidates.append(dict(label=label, score=float(score)))
    candidates.sort(key=lambda item: item['score'], reverse=True)
    candidates = candidates[:3]
    if not candidates:
        return _decision(reason='no_classification')
    top = candidates[0]
    accepted = top['score'] >= minimum
    return _decision(top['label'] if accepted else None, top['score'],
                     candidate=top['label'], reason='' if accepted else 'below_threshold',
                     candidates=candidates)


def _gesture_decision(result, minimum):
    if len(result.hand_landmarks) != 1 or len(result.gestures) != 1 or not result.gestures[0]:
        return _decision(reason='no_single_hand')
    categories = result.gestures[0]
    if len(categories) > 100: raise ValueError('手势模型返回过多类别')
    for category in categories:
        if not isinstance(category.category_name, str): raise ValueError('手势模型返回无效类别')
        score = category.score
        if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError('手势模型返回无效分数')
    top = max(categories, key=lambda category: category.score)
    label, score = top.category_name, top.score
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError('手势模型返回无效分数')
    if label not in GESTURE_NAMES or score < minimum:
        return _decision(score=float(score), candidate=label if isinstance(label, str) else None,
                         reason='unknown_gesture' if label not in GESTURE_NAMES else 'below_threshold')
    raw_points = result.hand_landmarks[0]
    if not isinstance(raw_points, (list, tuple)):
        raise ValueError('手势模型返回无效关键点列表')
    points = []
    for point in raw_points:
        try: x, y = point.x, point.y
        except (AttributeError, TypeError) as error:
            raise ValueError('手势模型关键点须有数值x/y坐标') from error
        if type(x) not in (int, float) or type(y) not in (int, float):
            raise ValueError('手势模型关键点不接受布尔值、字符串或其他隐式转换')
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            return _decision(score=float(score), candidate=label, reason='incomplete_hand')
        points.append((float(x), float(y)))
    points = tuple(points)
    if len(points) != 21 or any(not math.isfinite(v) or not 0 <= v <= 1 for point in points for v in point):
        return _decision(score=float(score), candidate=label, reason='incomplete_hand')
    return _decision(label, float(score), candidate=label, points=points)


def _fresh(timestamp):
    now = monotonic()
    return type(timestamp) in (int, float) and math.isfinite(timestamp) and 0 <= now-timestamp <= 1


class Vision:
    """Reuse local recognizers and a lazily opened PC camera.

    Models default to the installed SDK resources, with an optional override
    via ``model_dir`` or ``AI_MAKER_MODEL_DIR``. Files are
    ``efficientnet_lite0.tflite`` and ``gesture_recognizer.task``; no downloading
    occurs here. ``image`` accepts a local path, Pillow image, or SDK Frame.
    """
    def __init__(self, camera=0, model_dir=None, *, image_model=None):
        if type(camera) is not int or not 0 <= camera <= 20:
            raise ValueError('camera须为0～20整数')
        self.model_dir = model_directory(model_dir)
        self.image_model = Path(image_model).expanduser().resolve() if image_model is not None else None
        if self.image_model is not None and self.image_model.suffix.lower() != '.npz':
            raise ValueError('image_model须为课堂训练导出的.npz文件')
        self.camera = camera
        self._capture = self._classifier = self._gesture = self._mp = None
        self._trained_model = self._trained_extractor = None
        self._preview = None
        self._closed = False
        self._timestamp_ms = -1

    def _require(self):
        if self._closed: raise RuntimeError('Vision已经关闭，请新建实例')

    def _image_model(self):
        self._require()
        if self.image_model is not None:
            if self._trained_model is None:
                try:
                    from .learning.image import Model, Extractor
                except ImportError as error:
                    raise RuntimeError('课堂图像模型需要可选NumPy与Pillow依赖') from error
                trained = Model.load(self.image_model)
                extractor = Extractor(trained.mode)
                self._trained_model, self._trained_extractor = trained, extractor
            return self._trained_model
        if self._classifier is None:
            data = pretrained_bytes(self.model_dir, 'efficientnet_lite0.tflite')
            mp, python, vision = _framework()
            options = vision.ImageClassifierOptions(
                base_options=python.BaseOptions(model_asset_buffer=data),
                running_mode=vision.RunningMode.IMAGE, max_results=3)
            self._classifier = vision.ImageClassifier.create_from_options(options)
            self._mp = mp
        return self._classifier

    def _gesture_model(self):
        self._require()
        if self._gesture is None:
            data = pretrained_bytes(self.model_dir, 'gesture_recognizer.task')
            mp, python, vision = _framework()
            options = vision.GestureRecognizerOptions(
                base_options=python.BaseOptions(model_asset_buffer=data),
                running_mode=vision.RunningMode.VIDEO, num_hands=2,
                min_hand_detection_confidence=.5, min_hand_presence_confidence=.5,
                min_tracking_confidence=.5)
            self._gesture = vision.GestureRecognizer.create_from_options(options)
            self._mp = mp
        return self._gesture

    def _release_camera(self):
        capture, self._capture = self._capture, None
        if capture is not None: capture.release()

    def _camera_image(self):
        self._require()
        try:
            import cv2
            import numpy as np
            from PIL import Image
        except ImportError as error:
            raise RuntimeError('电脑摄像头需要OpenCV、NumPy和Pillow') from error
        if self._capture is None:
            capture = cv2.VideoCapture(self.camera, cv2.CAP_DSHOW if sys.platform == 'win32' else cv2.CAP_ANY)
            try:
                if not capture.isOpened(): raise RuntimeError('无法打开指定电脑摄像头')
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except BaseException:
                capture.release()
                raise
            self._capture = capture
        try:
            ok, bgr = self._capture.read()
            captured_at = monotonic()
            if (not ok or not isinstance(bgr, np.ndarray) or bgr.dtype != np.uint8
                    or bgr.ndim != 3 or bgr.shape[2] != 3 or min(bgr.shape[:2]) < 1
                    or bgr.shape[0]*bgr.shape[1] > MAX_IMAGE_PIXELS):
                raise RuntimeError('摄像头读取失败或返回无效图像')
            image = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        except BaseException:
            self._release_camera()
            raise
        return image, dict(source=f'camera:{self.camera}', static=False,
                           captured_at=captured_at, frame_id=uuid.uuid4().hex)

    def _input_image(self, image):
        try:
            from PIL import Image, ImageOps
        except ImportError as error:
            raise RuntimeError('图像识别需要可选Pillow依赖') from error
        if image is None: return self._camera_image()
        metadata = dict(source='provided_image', static=True, captured_at=None,
                        frame_id=uuid.uuid4().hex)
        if isinstance(image, (str, os.PathLike)):
            metadata['source'] = 'file'
            with Path(image).open('rb') as source:
                if source.seek(0, 2) > MAX_MODEL_BYTES: raise ValueError('图片文件超过32MiB')
                source.seek(0)
                with Image.open(source) as original:
                    if original.width*original.height > MAX_IMAGE_PIXELS: raise ValueError('图片超过1600万像素')
                    converted = ImageOps.exif_transpose(original).convert('RGB')
        elif isinstance(image, Frame):
            if image.width*image.height > MAX_IMAGE_PIXELS: raise ValueError('图片超过1600万像素')
            metadata.update(source=image.source, static=False, captured_at=image.captured_at,
                            frame_id=image.frame_id)
            mode = 'L' if image.pixel_format == 'gray8' else 'RGB'
            raw = 'BGR' if image.pixel_format == 'bgr24' else mode
            with Image.frombytes(mode, (image.width, image.height), image.pixels, 'raw', raw) as original:
                converted = original.convert('RGB')
        elif isinstance(image, Image.Image):
            if min(image.size) < 1 or image.width*image.height > MAX_IMAGE_PIXELS:
                raise ValueError('图片超过1600万像素或尺寸无效')
            converted = ImageOps.exif_transpose(image).convert('RGB')
        else:
            raise ValueError('image须为本地路径、Pillow图片或SDK Frame；不猜测数组RGB/BGR顺序')
        return converted, metadata

    def _mp_image(self, image):
        try:
            import numpy as np
        except ImportError as error:
            raise RuntimeError('图像识别需要可选NumPy依赖') from error
        pixels = np.ascontiguousarray(np.asarray(image, dtype=np.uint8))
        return self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=pixels)

    @staticmethod
    def _result(decision, image, metadata, model_id):
        return {**decision, **metadata, 'model_id':model_id,
                'physical_verified':False, 'image':image}

    def capture(self):
        """Capture one PC-camera RGB image without loading any recognition model.

        Caller owns the returned Pillow image and should close it after use.
        Repeated calls reuse this Vision instance's camera until close().
        """
        image, _ = self._camera_image()
        return image

    def _classroom_decision(self, image, minimum):
        from .learning.image import crop_roi, decide
        model = self._trained_model
        with crop_roi(image, model.roi) as selected:
            feature = self._trained_extractor.one(selected)
        scores = model.forward(feature)[0]
        # Classroom ROI and rejection settings belong to the exported model.
        # A caller's min_score may tighten, but never silently weaken them.
        threshold = max(model.threshold, minimum)
        prediction = decide(model.labels, scores, threshold, model.margin)
        candidates = sorted((dict(label=label, score=float(score)) for label, score in zip(model.labels, scores)),
                            key=lambda item: item['score'], reverse=True)[:3]
        decision = _decision(prediction['label'] if prediction['accepted'] else None,
                             prediction['score'], candidate=prediction['label'],
                             reason=prediction['reason'], candidates=candidates)
        decision.update(name=prediction['label'] if prediction['accepted'] else None,
                        roi=model.roi, threshold=threshold, margin=model.margin, gap=prediction['gap'])
        return decision

    def image(self, image=None, *, min_score=.65):
        """Classify one image/camera snapshot; caller owns result['image']."""
        _threshold(min_score)
        model = self._image_model()
        prepared, metadata = self._input_image(image)
        try:
            if self.image_model is not None:
                decision = self._classroom_decision(prepared, min_score)
                model_id = f'AI-Maker-{model.mode}-NPZ'
            else:
                decision = _image_decision(model.classify(self._mp_image(prepared)), min_score)
                model_id = 'EfficientNet-Lite0'
            if not metadata['static'] and not _fresh(metadata['captured_at']):
                decision.update(label=None, name=None, accepted=False, reason='stale_frame')
            return self._result(decision, prepared, metadata, model_id)
        except BaseException:
            prepared.close()
            raise

    def _gesture_for_image(self, model, image, metadata, minimum):
        captured_at = metadata['captured_at']
        if not _fresh(captured_at):
            return _decision(reason='stale_frame')
        stamp = max(int(captured_at*1000), self._timestamp_ms+1)
        self._timestamp_ms = stamp
        decision = _gesture_decision(model.recognize_for_video(self._mp_image(image), stamp), minimum)
        if not _fresh(captured_at):
            decision.update(label=None, name=None, accepted=False, reason='stale_frame', points=None)
        return decision

    def gesture_frame(self, frame, *, min_score=.65):
        """Recognize one SDK Frame without opening a camera or smoothing labels."""
        _threshold(min_score)
        if not isinstance(frame, Frame):
            raise ValueError('gesture_frame 须传入 SDK Frame')
        model = self._gesture_model()
        image, metadata = self._input_image(frame)
        try:
            decision = self._gesture_for_image(model, image, metadata, min_score)
            return self._result(decision, image, metadata, 'MediaPipe-GestureRecognizer')
        except BaseException:
            image.close()
            raise

    def gesture(self, *, min_score=.65, stable_frames=3):
        """Capture at most nine frames; return only a current, stable single hand."""
        _threshold(min_score)
        if type(stable_frames) is not int or not 1 <= stable_frames <= 9:
            raise ValueError('stable_frames须为1～9整数')
        model = self._gesture_model()
        candidate, count = None, 0
        for index in range(9):
            image, metadata = self._camera_image()
            try:
                decision = self._gesture_for_image(model, image, metadata, min_score)
                if not decision['accepted']:
                    return self._result(decision, image, metadata, 'MediaPipe-GestureRecognizer')
                count = count+1 if candidate == decision['label'] else 1
                candidate = decision['label']
                if count >= stable_frames:
                    return self._result(decision, image, metadata, 'MediaPipe-GestureRecognizer')
                if index == 8:
                    decision.update(label=None, name=None, accepted=False, reason='unstable_gesture', points=None)
                    return self._result(decision, image, metadata, 'MediaPipe-GestureRecognizer')
            except BaseException:
                image.close()
                raise
            image.close()

    def preview(self, result, *, title='AI识别预览'):
        """Show this result in a PC window; False means Q/Esc/X requested exit.

        Explicit UI operation on the main thread. Recognition itself remains
        window-free. The window owns only its thumbnail, never result['image'].
        """
        self._require()
        if self._preview is None:
            from .vision_preview import RecognitionPreview
            self._preview = RecognitionPreview(title)
        return self._preview.show(result)

    def preview_wait(self, seconds=0):
        """Wait while servicing the explicit preview window; False after exit."""
        self._require()
        if self._preview is None:
            raise RuntimeError('请先调用preview(result)打开识别窗口')
        return self._preview.wait(seconds)

    def close(self):
        """Close all owned resources once, reporting cleanup failures afterward."""
        if self._closed: return
        self._closed = True
        resources = [(self._preview, 'close'), (self._capture, 'release'),
                     (self._classifier, 'close'), (self._gesture, 'close')]
        self._preview = self._capture = self._classifier = self._gesture = None
        self._trained_model = self._trained_extractor = None
        errors = []
        for resource, method in resources:
            if resource is not None:
                try: getattr(resource, method)()
                except Exception as error: errors.append(str(error))
        if errors: raise RuntimeError('Vision资源释放未确认：'+'; '.join(errors))

    def __enter__(self):
        self._require()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None:
            self.close()
        else:
            try: self.close()
            except Exception as error: warnings.warn(str(error), RuntimeWarning)


def recognize_image(image=None, *, camera=0, model_dir=None, min_score=.65, image_model=None):
    """One-shot image/camera classification. Reuse Vision for a loop."""
    with Vision(camera=camera, model_dir=model_dir, image_model=image_model) as recognizer:
        return recognizer.image(image, min_score=min_score)


def recognize_gesture(*, camera=0, model_dir=None, min_score=.65, stable_frames=3):
    """One-shot stable gesture recognition; closes its camera before returning."""
    with Vision(camera=camera, model_dir=model_dir) as recognizer:
        return recognizer.gesture(min_score=min_score, stable_frames=stable_frames)


__all__ = ['Vision', 'recognize_image', 'recognize_gesture', 'GESTURE_NAMES']
