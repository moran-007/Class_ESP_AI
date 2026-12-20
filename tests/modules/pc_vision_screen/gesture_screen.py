"""电脑手势→默认7P ST7789；--run才打开屏幕，Q/Esc退出。"""
import argparse
import json
import math
from pathlib import Path
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (ASSET_DIR, StableGate, add_common_arguments, check_readiness,
                    screen_session, validate_options)

LABELS = {'Closed_Fist':'握拳', 'Open_Palm':'张开手掌', 'Pointing_Up':'食指向上',
          'Thumb_Down':'拇指向下', 'Thumb_Up':'点赞', 'Victory':'胜利手势',
          'ILoveYou':'我爱你手势'}


def gesture_result(result, min_score=.65):
    """Unknown, low score, multi-hand and incomplete landmarks never reuse a label."""
    empty = dict(label=None, display='未识别到手势', score=None, points=None,
                 accepted=False, score_kind='model_score')
    if len(result.hand_landmarks) != 1 or len(result.gestures) != 1 or not result.gestures[0]:
        return {**empty, 'reason':'keep exactly one complete hand in view'}
    top = max(result.gestures[0], key=lambda category: category.score)
    label, score = top.category_name, float(top.score)
    if label not in LABELS or not math.isfinite(score) or not min_score <= score <= 1:
        return {**empty, 'reason':'unknown gesture or below threshold'}
    points = [(float(p.x),float(p.y)) for p in result.hand_landmarks[0]]
    if len(points) != 21 or any(not math.isfinite(v) or not 0 <= v <= 1 for p in points for v in p):
        return {**empty, 'reason':'hand is incomplete or outside the frame'}
    return dict(label=label, display=LABELS[label], score=score, points=points,
                accepted=True, score_kind='model_score', reason='')


class GestureBackend:
    def __init__(self, model_path, min_score=.65):
        from ai_robot.vision_models import pretrained_bytes
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        path = Path(model_path).expanduser().resolve()
        options = vision.GestureRecognizerOptions(
            base_options=python.BaseOptions(model_asset_buffer=pretrained_bytes(path.parent, path.name)),
            running_mode=vision.RunningMode.VIDEO, num_hands=2,
            min_hand_detection_confidence=.5, min_hand_presence_confidence=.5,
            min_tracking_confidence=.5)
        self.detector = vision.GestureRecognizer.create_from_options(options)
        self.mp, self.min_score, self.last_timestamp = mp, min_score, -1

    def predict(self, rgb, timestamp_ms):
        timestamp_ms = max(int(timestamp_ms), self.last_timestamp+1)
        self.last_timestamp = timestamp_ms
        frame = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        return gesture_result(self.detector.recognize_for_video(frame, timestamp_ms), self.min_score)

    def close(self):
        if self.detector is not None:
            detector, self.detector = self.detector, None
            detector.close()

    def __enter__(self): return self
    def __exit__(self, *_): self.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_arguments(parser)
    parser.add_argument('--model', type=Path, default=ASSET_DIR/'gesture_recognizer.task')
    options = parser.parse_args(argv)
    try:
        validate_options(options)
        readiness = check_readiness(options.model)
        readiness.update(port=options.port, camera=options.camera, output_mode=options.mode)
        if options.check or not (options.run or options.preview):
            print(json.dumps(readiness, ensure_ascii=False, indent=2))
            return 0 if readiness['available'] else 1
        if not readiness['available']:
            raise RuntimeError('条件未准备好，请运行准备视觉模块测试.cmd：'+json.dumps(readiness,ensure_ascii=False))
        import cv2
        from ai_robot.learning.gesture import HAND_EDGES
        gate = StableGate(frames=3, max_age=1)
        with GestureBackend(options.model, options.min_score) as backend, screen_session(options) as screen:
            camera = cv2.VideoCapture(options.camera, cv2.CAP_DSHOW if sys.platform == 'win32' else cv2.CAP_ANY)
            try:
                if not camera.isOpened(): raise RuntimeError('无法打开指定电脑摄像头')
                camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640); camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                window = 'Gesture module - Q/Esc to exit'
                started, last_send, last_display = time.monotonic(), 0, None
                print('只改变屏幕；3帧稳定后更新，未知/多手会清除候选。最长运行',options.duration,'秒。')
                while time.monotonic()-started < options.duration:
                    ok, bgr = camera.read()
                    if not ok:
                        if screen: screen.show('摄像头读取失败')
                        raise RuntimeError('摄像头读取失败，测试已停止')
                    captured_at = time.monotonic()
                    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                    prediction = backend.predict(rgb, int(captured_at*1000))
                    label = gate.observe(prediction['label'], captured_at)
                    visible = LABELS[label] if label else ('等待稳定手势' if prediction['accepted'] else '未识别到手势')
                    state = label if label else visible
                    now = time.monotonic()
                    if screen and state != last_display and now-last_send >= .7:
                        report = screen.show(visible, prediction['score'] if label else None,
                                             points=prediction['points'] if label else None)
                        print(json.dumps(report,ensure_ascii=False))
                        last_display, last_send = state, time.monotonic()
                    preview = bgr.copy()
                    if prediction['points']:
                        h,w = preview.shape[:2]
                        points = [(int(x*w),int(y*h)) for x,y in prediction['points']]
                        for a,b in HAND_EDGES: cv2.line(preview,points[a],points[b],(0,220,160),2)
                    text = f'{prediction["label"] or "Unknown"}  stable={gate.count}/3'
                    cv2.putText(preview,text,(12,28),cv2.FONT_HERSHEY_SIMPLEX,.7,(0,255,255),2)
                    cv2.imshow(window,preview)
                    if cv2.waitKey(1)&255 in (27,ord('q'),ord('Q')): break
                    if cv2.getWindowProperty(window,cv2.WND_PROP_VISIBLE) < 1: break
            finally:
                camera.release()
                cv2.destroyAllWindows()
        return 0
    except (OSError, RuntimeError, ValueError, ImportError) as error:
        print('手势模块测试未完成：'+str(error),file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        print('手势模块测试失败，未重试：'+str(error),file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
