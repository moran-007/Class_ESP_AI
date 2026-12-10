"""电脑图片/摄像头快照分类→屏幕模块测试；--run 才连接屏幕，无SD。

默认和 --check 只检查条件。--preview 仅电脑预览；摄像头按空格识别
当前一帧，Q/Esc退出。模型须由准备脚本预先下载，不在运行时下载。
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
import time

_module_directory = str(Path(__file__).resolve().parent)
_inserted_directory = _module_directory not in sys.path
if _inserted_directory:
    sys.path.insert(0, _module_directory)
try:
    from common import (ASSET_DIR, add_common_arguments, check_readiness,
                        load_rgb, screen_session, validate_options)
finally:
    if _inserted_directory:
        sys.path.remove(_module_directory)


WINDOW = 'AI Maker image classifier | SPACE: classify snapshot | Q: quit'


class ImageClassifierBackend:
    """Local MediaPipe ImageClassifier; importing this script loads no model."""

    def __init__(self, model_path):
        path = Path(model_path).expanduser().resolve()
        if path.suffix.lower() != '.tflite' or not path.is_file():
            raise FileNotFoundError('需要已准备的本地EfficientNet-Lite0 .tflite模型')
        if not 0 < path.stat().st_size <= 64 * 1024 * 1024:
            raise ValueError('图像分类模型大小须在1字节～64MiB内')
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        self.mp = mp
        self.closed = False
        options = vision.ImageClassifierOptions(
            base_options=python.BaseOptions(model_asset_path=str(path)),
            running_mode=vision.RunningMode.IMAGE,
            max_results=3)
        self.classifier = vision.ImageClassifier.create_from_options(options)

    def classify_image(self, image, min_score=.65):
        """Return a data-only decision; scores are model scores, not calibration."""
        if self.closed:
            raise RuntimeError('图像分类器已经关闭')
        if type(min_score) not in (int, float) or not math.isfinite(min_score) or not 0 <= min_score <= 1:
            raise ValueError('最低分须为0～1有限数')
        import numpy as np
        from PIL import Image
        if not isinstance(image, Image.Image) or min(image.size) < 1 or image.width * image.height > 16_000_000:
            raise ValueError('需要最多1600万像素的PIL图片')
        rgb = np.ascontiguousarray(np.asarray(image.convert('RGB'), dtype=np.uint8))
        result = self.classifier.classify(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb))
        heads = result.classifications
        categories = heads[0].categories if heads else []
        candidates = []
        for category in categories:
            label, score = category.category_name, category.score
            if (not isinstance(label, str) or not label.strip() or len(label) > 256
                    or any(ord(c) < 32 for c in label)):
                raise ValueError('分类器返回无效类名')
            if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError('分类器返回无效分数')
            candidates.append({'label': label, 'score': float(score)})
        candidates.sort(key=lambda item: item['score'], reverse=True)
        top = candidates[0] if candidates else None
        accepted = bool(top and top['score'] >= min_score)
        return {'label': top['label'] if accepted else None,
                'candidate': top['label'] if top else None,
                'score': top['score'] if top else None,
                'accepted': accepted,
                'reason': '' if accepted else 'below threshold' if top else 'no classification',
                'score_kind': 'model_score', 'candidates': candidates,
                'model': 'EfficientNet-Lite0', 'physical_verified': False}

    def close(self):
        if not self.closed:
            self.closed = True
            self.classifier.close()


def _print_result(result):
    print(json.dumps(result, ensure_ascii=False), flush=True)


def _show_result(screen, options, image, result):
    _print_result(result)
    if screen is not None:
        payload = image.copy() if options.mode == 'image' else None
        try:
            screen.show(result['label'] or 'Unknown', result['score'], image=payload)
        finally:
            if payload is not None:
                payload.close()


def _preview(image, result=None, *, camera=False):
    """Draw on a separate copy; recognition and board image keep source pixels."""
    import cv2
    import numpy as np
    with image.convert('RGB') as converted:
        frame = cv2.cvtColor(np.asarray(converted), cv2.COLOR_RGB2BGR)
    height, width = frame.shape[:2]
    scale = min(1., 960 / width, 720 / height)
    if scale < 1:
        frame = cv2.resize(frame, (max(1, round(width*scale)), max(1, round(height*scale))))
    status = 'SPACE: classify current snapshot | Q / Esc: quit' if camera else 'Static image result | Q / Esc: quit'
    if result is not None:
        score = '' if result['score'] is None else f" ({result['score']:.2f})"
        status = ('Last snapshot: ' if camera else '') + (result['label'] or 'Unknown / below threshold') + score
    cv2.putText(frame, status[:100], (8, 22), cv2.FONT_HERSHEY_SIMPLEX,
                .5, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(frame, status[:100], (8, 22), cv2.FONT_HERSHEY_SIMPLEX,
                .5, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imshow(WINDOW, frame)


def _destroy_window():
    import cv2
    try:
        cv2.destroyWindow(WINDOW)
    except cv2.error:
        # A failed read or failed window creation may leave no OpenCV window.
        pass


def _window_closed():
    import cv2
    try:
        return cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1
    except cv2.error:
        return True


def _static(backend, image, options):
    import cv2
    result = backend.classify_image(image, options.min_score)
    result.update(source='static_file', static=True)
    # Classify before connecting the board; invalid images/models never take it.
    with screen_session(options) as screen:
        _show_result(screen, options, image, result)
        start = time.monotonic()
        try:
            while time.monotonic() - start < options.duration:
                _preview(image, result)
                if cv2.waitKey(30) & 0xff in (ord('q'), ord('Q'), 27) or _window_closed():
                    break
        finally:
            _destroy_window()


def _camera(backend, options):
    import cv2
    from PIL import Image
    with ExitStack() as stack:
        cap = cv2.VideoCapture(options.camera)
        stack.callback(cap.release)
        if not cap.isOpened():
            raise RuntimeError('无法打开电脑摄像头；请检查编号及Windows摄像头权限')
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        screen = stack.enter_context(screen_session(options))
        start = time.monotonic()
        result = None
        try:
            while time.monotonic() - start < options.duration:
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError('摄像头读取失败；本次停止，不重发旧结果')
                with Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)) as image:
                    _preview(image, result, camera=True)
                    key = cv2.waitKey(30) & 0xff
                    if key in (ord('q'), ord('Q'), 27) or _window_closed():
                        break
                    if key == 32:
                        result = backend.classify_image(image, options.min_score)
                        result.update(source='camera_snapshot', static=True)
                        _show_result(screen, options, image, result)
        finally:
            _destroy_window()


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_arguments(parser)
    parser.add_argument('--model', type=Path, default=ASSET_DIR / 'efficientnet_lite0.tflite')
    parser.add_argument('--image', type=Path, help='静态图片；省略则摄像头按空格识别一帧')
    return parser


def main(argv=None):
    options = build_parser().parse_args(argv)
    try:
        validate_options(options)
        readiness = check_readiness(options.model)
        readiness = dict(readiness, module='image_screen', score_kind='model_score',
                         input='file' if options.image is not None else 'camera-snapshot',
                         port=options.port, camera=options.camera, output_mode=options.mode)
        if options.image is not None and not options.image.is_file():
            readiness['available'] = False
            readiness['input_error'] = '静态图片文件不存在'
        if options.check or not (options.run or options.preview):
            print(json.dumps(readiness, ensure_ascii=False))
            return 0 if readiness['available'] else 1
        if not readiness['available']:
            print(json.dumps(readiness, ensure_ascii=False), file=sys.stderr)
            return 1
        with ExitStack() as stack:
            image = load_rgb(options.image) if options.image is not None else None
            if image is not None:
                stack.callback(image.close)
            backend = ImageClassifierBackend(options.model)
            stack.callback(backend.close)
            if image is not None:
                _static(backend, image, options)
            else:
                _camera(backend, options)
        return 0
    except Exception as error:
        print('图片识别模块测试未完成：' + str(error), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
