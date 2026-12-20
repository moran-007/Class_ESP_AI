"""Python recognition results and resource ownership; no real camera/network."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ai_robot import Frame
from ai_robot import vision


def hand(label='Thumb_Up', score=.9, count=1):
    return SimpleNamespace(
        hand_landmarks=[[SimpleNamespace(x=.5, y=.5) for _ in range(21)] for _ in range(count)],
        gestures=[[SimpleNamespace(category_name=label, score=score)] for _ in range(count)])


class LazyVisionTests(unittest.TestCase):
    def test_import_and_construction_do_not_load_optional_backends_or_open_camera(self):
        code = """import sys
from ai_robot.vision import Vision
item=Vision()
assert not {'numpy','PIL','cv2','mediapipe'}.intersection(sys.modules)
item.close()
assert not {'numpy','PIL','cv2','mediapipe'}.intersection(sys.modules)
"""
        completed = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)


@unittest.skipUnless(importlib.util.find_spec('numpy') and importlib.util.find_spec('PIL'),
                     'optional NumPy/Pillow dependencies')
class VisionTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from PIL import Image
        self.np, self.Image = np, Image
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.folder = Path(self.directory.name)
        for name in ('efficientnet_lite0.tflite', 'gesture_recognizer.task'):
            (self.folder/name).write_bytes(b'fake local asset, never loaded by a real framework')
        self.images, self.captures = [], []
        self.classified, self.stamps, self.options = [], [], []
        self.gesture_results = [hand()]
        self.classifier_closed = self.gesture_closed = 0
        owner = self
        class Classifier:
            def classify(self, image):
                owner.classified.append(image.data.copy())
                return SimpleNamespace(classifications=[SimpleNamespace(categories=[
                    SimpleNamespace(category_name='banana', score=.9),
                    SimpleNamespace(category_name='lemon', score=.05)])])
            def close(self): owner.classifier_closed += 1
        class Gesture:
            def recognize_for_video(self, image, stamp):
                owner.stamps.append(stamp)
                return owner.gesture_results.pop(0) if len(owner.gesture_results)>1 else owner.gesture_results[0]
            def close(self): owner.gesture_closed += 1
        self.classifier, self.gesture = Classifier(), Gesture()
        def options(kind, **kwargs):
            self.options.append((kind, kwargs))
            return SimpleNamespace(**kwargs)
        self.mp = SimpleNamespace(Image=lambda **kwargs:SimpleNamespace(**kwargs),
                                  ImageFormat=SimpleNamespace(SRGB='srgb'))
        self.python = SimpleNamespace(BaseOptions=lambda **kwargs:SimpleNamespace(**kwargs))
        self.backend = SimpleNamespace(
            RunningMode=SimpleNamespace(IMAGE='image', VIDEO='video'),
            ImageClassifierOptions=lambda **kwargs:options('image', **kwargs),
            GestureRecognizerOptions=lambda **kwargs:options('gesture', **kwargs),
            ImageClassifier=SimpleNamespace(create_from_options=lambda options:self.classifier),
            GestureRecognizer=SimpleNamespace(create_from_options=lambda options:self.gesture))
        self.framework = patch.object(vision, '_framework', return_value=(self.mp, self.python, self.backend))
        self.framework.start(); self.addCleanup(self.framework.stop)
        class Capture:
            def __init__(self, *args):
                self.args, self.released, self.reads = args, 0, 0
                self.opened, self.valid = True, True
                owner.captures.append(self)
            def isOpened(self): return self.opened
            def set(self, *args): pass
            def read(self):
                self.reads += 1
                return self.valid, np.full((8, 10, 3), [0, 0, 255], dtype=np.uint8)
            def release(self): self.released += 1
        self.Capture = Capture
        self.cv2 = SimpleNamespace(VideoCapture=Capture, CAP_DSHOW=700, CAP_ANY=0,
                                   CAP_PROP_FRAME_WIDTH=3, CAP_PROP_FRAME_HEIGHT=4,
                                   CAP_PROP_BUFFERSIZE=38, COLOR_BGR2RGB=1,
                                   cvtColor=lambda array, code:np.ascontiguousarray(array[:,:,::-1]))
        self.camera_patch = patch.dict(sys.modules, {'cv2':self.cv2})
        self.camera_patch.start(); self.addCleanup(self.camera_patch.stop)

    def keep(self, result):
        self.images.append(result['image'])
        self.addCleanup(result['image'].close)
        return result

    def test_static_images_have_no_camera_no_fabricated_capture_time_and_own_pixels(self):
        source = self.Image.new('RGB', (12, 9), 'blue')
        self.addCleanup(source.close)
        with vision.Vision(model_dir=self.folder) as recognizer:
            result = self.keep(recognizer.image(source))
            rejected = self.keep(recognizer.image(source, min_score=.95))
            self.assertEqual(result['label'], 'banana')
            self.assertEqual(result['name'], 'banana')
            self.assertIsNone(rejected['label'])
            self.assertEqual(rejected['candidate'], 'banana')
            self.assertEqual(rejected['reason'], 'below_threshold')
            self.assertTrue(result['static'])
            self.assertIsNone(result['captured_at'])
            self.assertFalse(result['physical_verified'])
            result['image'].putpixel((0, 0), (255, 0, 0))
            self.assertEqual(source.getpixel((0, 0)), (0, 0, 255))
            self.assertEqual(rejected['image'].getpixel((0, 0)), (0, 0, 255))
        self.assertEqual(self.captures, [])
        self.assertEqual(self.classifier_closed, 1)
        self.assertEqual(result['image'].size, (12, 9), 'Vision.close must not close returned images')
        self.assertEqual(len(self.options), 1, 'reuse one local classifier')

    def test_path_and_sdk_frame_input_preserve_original_pixel_order(self):
        path = self.folder/'photo.png'
        with self.Image.new('RGB', (4, 3), 'green') as image: image.save(path)
        frame = Frame(bytes([0,0,255])*6, 3, 2, 'bgr24', 'f1', 'camera:2')
        with vision.Vision(model_dir=self.folder) as recognizer:
            loaded = self.keep(recognizer.image(path))
            supplied = self.keep(recognizer.image(frame))
            self.assertEqual(loaded['source'], 'file')
            self.assertTrue(loaded['static'])
            self.assertEqual(supplied['frame_id'], 'f1')
            self.assertEqual(supplied['captured_at'], frame.captured_at)
            self.assertEqual(tuple(self.classified[-1][0,0]), (255,0,0))
            with self.assertRaises(ValueError): recognizer.image(self.np.zeros((2,2,3),self.np.uint8))
        self.assertEqual(self.captures, [])

    def test_one_shot_camera_result_survives_owned_camera_and_model_close(self):
        result = self.keep(vision.recognize_image(camera=2, model_dir=self.folder))
        self.assertEqual(result['source'], 'camera:2')
        self.assertFalse(result['static'])
        self.assertEqual(result['image'].getpixel((0,0)), (255,0,0))
        self.assertEqual((self.captures[0].reads, self.captures[0].released), (1,1))
        self.assertEqual(self.classifier_closed, 1)

    def test_gesture_stability_and_each_call_clears_unknown_or_multi_hand(self):
        self.gesture_results = [hand(), hand(), hand(), hand(count=2), hand(), hand(), hand()]
        with vision.Vision(model_dir=self.folder) as recognizer:
            first = self.keep(recognizer.gesture())
            unknown = self.keep(recognizer.gesture())
            again = self.keep(recognizer.gesture())
            self.assertEqual(first['label'], 'Thumb_Up')
            self.assertEqual(first['name'], '点赞')
            self.assertEqual(len(first['points']), 21)
            self.assertFalse(unknown['accepted'])
            self.assertEqual(unknown['reason'], 'no_single_hand')
            self.assertEqual(again['label'], 'Thumb_Up')
        self.assertEqual(self.captures[0].reads, 7)
        self.assertTrue(all(a<b for a,b in zip(self.stamps,self.stamps[1:])))
        self.assertEqual((self.gesture_closed, self.captures[0].released), (1,1))
        self.assertEqual(self.options[0][1]['num_hands'], 2)

    def test_external_gesture_frame_reuses_model_without_opening_pc_camera(self):
        with vision.Vision(model_dir=self.folder) as recognizer:
            for number in ("1", "2"):
                frame = Frame(bytes([255, 0, 0]) * 12, 4, 3, "rgb24", number, "board-camera:test")
                result = self.keep(recognizer.gesture_frame(frame))
                self.assertEqual((result["label"], result["frame_id"], result["source"]),
                                 ("Thumb_Up", number, frame.source))
            with self.assertRaises(ValueError):
                recognizer.gesture_frame(None)
        self.assertEqual(self.captures, [])
        self.assertLess(*self.stamps)
        self.assertEqual(self.gesture_closed, 1)

    def test_unknown_low_score_out_of_frame_and_stale_frames_return_no_label(self):
        for raw in (hand('None'), hand(score=.1), hand(count=0)):
            self.assertFalse(vision._gesture_decision(raw,.65)['accepted'])
        raw=hand(); raw.hand_landmarks[0][0].x=1.1
        self.assertEqual(vision._gesture_decision(raw,.65)['reason'], 'incomplete_hand')
        with vision.Vision(model_dir=self.folder) as recognizer:
            with patch.object(vision, 'monotonic', side_effect=[10,10.1,12]):
                stale = self.keep(recognizer.gesture(stable_frames=1))
            self.assertIsNone(stale['label'])
            self.assertEqual(stale['reason'], 'stale_frame')
            self.assertEqual(stale['captured_at'], 10)
            self.assertIsNone(stale['points'])

    def test_nine_alternating_frames_reject_instead_of_reusing_last_candidate(self):
        self.gesture_results=[hand('Thumb_Up' if index%2 else 'Open_Palm') for index in range(9)]
        with vision.Vision(model_dir=self.folder) as recognizer:
            result=self.keep(recognizer.gesture())
        self.assertIsNone(result['label'])
        self.assertEqual(result['candidate'], 'Open_Palm')
        self.assertEqual(result['reason'], 'unstable_gesture')
        self.assertEqual(self.captures[0].reads, 9)

    def test_invalid_options_and_missing_models_never_open_a_camera(self):
        with vision.Vision(model_dir=self.folder) as recognizer:
            for value in (True, -1, 1.1, float('nan')):
                with self.assertRaises(ValueError): recognizer.image(min_score=value)
            for value in (True, 0, 10):
                with self.assertRaises(ValueError): recognizer.gesture(stable_frames=value)
        self.assertEqual(self.options, [])
        (self.folder/'gesture_recognizer.task').unlink()
        with vision.Vision(model_dir=self.folder) as recognizer:
            with self.assertRaises(FileNotFoundError): recognizer.gesture()
        for camera in (True,-1,21,'0'):
            with self.assertRaises(ValueError): vision.Vision(camera=camera)
        self.assertEqual(self.captures, [])

    def test_open_read_and_inference_errors_release_resources_without_retry(self):
        owner=self
        class BadOpen(self.Capture):
            def __init__(self,*args): super().__init__(*args); self.opened=False
        with patch.object(self.cv2,'VideoCapture',BadOpen), vision.Vision(model_dir=self.folder) as recognizer:
            with self.assertRaises(RuntimeError): recognizer.image()
        self.assertEqual((self.captures[-1].reads,self.captures[-1].released),(0,1))
        class BadRead(self.Capture):
            def __init__(self,*args): super().__init__(*args); self.valid=False
        with patch.object(self.cv2,'VideoCapture',BadRead), vision.Vision(model_dir=self.folder) as recognizer:
            with self.assertRaises(RuntimeError): recognizer.image()
        self.assertEqual((self.captures[-1].reads,self.captures[-1].released),(1,1))
        with patch.object(self.classifier,'classify',side_effect=RuntimeError('synthetic inference failure')):
            with self.assertRaises(RuntimeError): vision.recognize_image(model_dir=self.folder)
        self.assertEqual((self.captures[-1].reads,self.captures[-1].released),(1,1))

    def test_close_attempts_every_resource_even_if_one_cleanup_fails(self):
        recognizer=vision.Vision(model_dir=self.folder)
        calls=[]
        def fail(): calls.append('camera'); raise OSError('synthetic release failure')
        recognizer._capture=SimpleNamespace(release=fail)
        recognizer._classifier=SimpleNamespace(close=lambda:calls.append('image'))
        recognizer._gesture=SimpleNamespace(close=lambda:calls.append('gesture'))
        with self.assertRaisesRegex(RuntimeError,'释放未确认'): recognizer.close()
        self.assertEqual(calls,['camera','image','gesture'])
        recognizer.close()
        self.assertEqual(len(calls),3)
        with self.assertRaises(RuntimeError): recognizer.image()

    def test_bad_framework_scores_and_categories_fail_with_value_error(self):
        for score in (True, float('nan'), float('inf'), -1, 1.1, '0.9'):
            with self.subTest(score=score), self.assertRaises(ValueError):
                vision._gesture_decision(hand(score=score), .65)
            raw=SimpleNamespace(classifications=[SimpleNamespace(categories=[
                SimpleNamespace(category_name='banana',score=score)])])
            with self.subTest(image_score=score), self.assertRaises(ValueError):
                vision._image_decision(raw, .65)
        raw=hand(); raw.gestures[0][0].category_name=[]
        with self.assertRaises(ValueError): vision._gesture_decision(raw, .65)

    def test_future_capture_is_rejected_before_inference_and_context_preserves_original_error(self):
        with vision.Vision(model_dir=self.folder) as recognizer:
            with patch.object(vision, 'monotonic', side_effect=[12,10]):
                future=self.keep(recognizer.gesture(stable_frames=1))
            self.assertEqual(future['reason'],'stale_frame')
            self.assertEqual(self.stamps,[])
        item=vision.Vision(model_dir=self.folder)
        item._capture=SimpleNamespace(release=lambda:(_ for _ in ()).throw(OSError('cleanup failed')))
        with self.assertWarnsRegex(RuntimeWarning,'释放未确认'), self.assertRaisesRegex(ValueError,'original'):
            with item:
                raise ValueError('original')

    def test_gesture_rejects_coercible_or_malformed_landmarks_and_labels(self):
        for x,y in ((True,'0.5'),('0.5',.5),(.5,False),([], .5)):
            raw=hand()
            raw.hand_landmarks[0]=[SimpleNamespace(x=x,y=y)]*21
            with self.subTest(x=x,y=y), self.assertRaises(ValueError):
                vision._gesture_decision(raw,.65)
        for point in (None, {}, SimpleNamespace(x=.5), (.5,.5)):
            raw=hand(); raw.hand_landmarks[0][0]=point
            with self.subTest(point=point), self.assertRaises(ValueError):
                vision._gesture_decision(raw,.65)
        for label in (True, [], {}, None):
            with self.subTest(label=label), self.assertRaises(ValueError):
                vision._gesture_decision(hand(label=label),.65)


if __name__=='__main__': unittest.main()
