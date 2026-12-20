"""ImageClassifier module flows with synthetic pixels and no camera/USB/network."""
import argparse
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import importlib.util
import io
from pathlib import Path
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image


SCRIPT = Path(__file__).resolve().parents[1] / 'modules/pc_vision_screen/image_screen.py'


class ImageScreenModuleTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.folder = Path(self.directory.name)
        self.model = self.folder / 'efficientnet_lite0.tflite'
        self.model.write_bytes(b'fake model; never used by a real backend')
        self.image_path = self.folder / 'source.png'
        Image.new('RGB', (48, 32), (10, 20, 30)).save(self.image_path)
        self.screen_calls = []
        self.session_calls = []
        self.backend_calls = {'closed': 0, 'classified': 0, 'options': []}
        window_property = patch.object(cv2, 'getWindowProperty', return_value=1)
        window_property.start()
        self.addCleanup(window_property.stop)
        fake_common = ModuleType('common')
        fake_common.ASSET_DIR = self.folder
        fake_common.add_common_arguments = self.arguments
        fake_common.validate_options = lambda options: None
        fake_common.check_readiness = lambda path: {'available': path.is_file(), 'missing': []}
        @contextmanager
        def screen_session(options):
            self.session_calls.append(('enter', options.run, options.preview))
            def show(label, score=None, **kwargs):
                if kwargs.get('image') is not None:
                    received = kwargs['image']
                    kwargs = dict(kwargs, image=received.copy(), received_image=received)
                self.screen_calls.append((label, score, kwargs))
            screen = SimpleNamespace(show=show)
            try:
                yield screen if options.run else None
            finally:
                self.session_calls.append(('exit',))
        fake_common.screen_session = screen_session
        def load_rgb(path):
            with Image.open(path) as source:
                return source.convert('RGB')
        fake_common.load_rgb = load_rgb
        self.common_patch = patch.dict('sys.modules', {'common': fake_common})
        self.common_patch.start()
        self.addCleanup(self.common_patch.stop)
        spec = importlib.util.spec_from_file_location('image_screen_test_case', SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    @staticmethod
    def arguments(parser):
        run = parser.add_mutually_exclusive_group()
        run.add_argument('--run', action='store_true')
        run.add_argument('--preview', action='store_true')
        parser.add_argument('--check', action='store_true')
        parser.add_argument('--port', default='COM5')
        parser.add_argument('--camera', type=int, default=0)
        parser.add_argument('--mode', choices=('text', 'image'), default='text')
        parser.add_argument('--duration', type=float, default=60)
        parser.add_argument('--min-score', type=float, default=.65)

    def fake_mediapipe(self, *, score=.9, fail=False, empty=False):
        observed = self.backend_calls
        mp, tasks, python, vision = [ModuleType(name) for name in
                                    ('mediapipe', 'mediapipe.tasks', 'mediapipe.tasks.python',
                                     'mediapipe.tasks.python.vision')]
        mp.ImageFormat = SimpleNamespace(SRGB='srgb')
        mp.Image = lambda **kwargs: SimpleNamespace(**kwargs)
        python.BaseOptions = lambda **kwargs: SimpleNamespace(**kwargs)
        vision.RunningMode = SimpleNamespace(IMAGE='image')
        def options(**kwargs):
            observed['options'].append(kwargs)
            return SimpleNamespace(**kwargs)
        vision.ImageClassifierOptions = options
        class Classifier:
            def classify(self, image):
                observed['classified'] += 1
                observed['pixels'] = image.data.copy()
                if fail:
                    raise RuntimeError('synthetic classifier failure')
                categories = [] if empty else [SimpleNamespace(category_name='apple', score=score)]
                return SimpleNamespace(classifications=[SimpleNamespace(categories=categories)])
            def close(self):
                observed['closed'] += 1
        vision.ImageClassifier = SimpleNamespace(create_from_options=lambda options: Classifier())
        mp.tasks = tasks
        tasks.python = python
        python.vision = vision
        return patch.dict('sys.modules', {module.__name__: module for module in (mp, tasks, python, vision)})

    def main(self, args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return self.module.main(['--model', str(self.model), *args])

    def test_default_and_check_never_load_classifier_camera_or_screen(self):
        with patch.object(self.module, 'ImageClassifierBackend', side_effect=AssertionError('unexpected model load')), \
                patch.object(cv2, 'VideoCapture', side_effect=AssertionError('unexpected camera')):
            self.assertEqual(self.main([]), 0)
            self.assertEqual(self.main(['--run', '--check', '--image', str(self.image_path)]), 0)
            self.assertEqual(self.main(['--check', '--image', str(self.folder/'missing.png')]), 1)
        self.assertEqual(self.session_calls, [])

    def test_static_file_uses_image_api_without_opening_camera_and_preserves_pixels(self):
        with self.fake_mediapipe(), patch.object(cv2, 'VideoCapture', side_effect=AssertionError('static input must not open camera')), \
                patch.object(cv2, 'imshow'), patch.object(cv2, 'destroyWindow'), patch.object(cv2, 'waitKey', return_value=ord('q')):
            self.assertEqual(self.main(['--run', '--image', str(self.image_path), '--mode', 'image']), 0)
        self.assertEqual(self.backend_calls['closed'], 1)
        options = self.backend_calls['options'][0]
        self.assertEqual(options['base_options'].model_asset_buffer, self.model.read_bytes())
        self.assertEqual(options['running_mode'], 'image')
        self.assertEqual(options['max_results'], 3)
        self.assertEqual(self.screen_calls[0][:2], ('apple', .9))
        shown = self.screen_calls[0][2]['image']
        self.assertEqual(shown.getpixel((0, 0)), (10, 20, 30))
        with self.assertRaises(ValueError):
            self.screen_calls[0][2]['received_image'].getpixel((0, 0))
        shown.close()
        self.assertTrue(np.all(self.backend_calls['pixels'] == [10, 20, 30]))
        self.assertEqual(self.session_calls[-1], ('exit',))

    def test_preview_has_no_screen_and_rejection_is_explicit(self):
        with self.fake_mediapipe(score=.4), patch.object(cv2, 'imshow'), \
                patch.object(cv2, 'destroyWindow'), patch.object(cv2, 'waitKey', return_value=27):
            self.assertEqual(self.main(['--preview', '--image', str(self.image_path)]), 0)
            backend = self.module.ImageClassifierBackend(self.model)
            try:
                result = backend.classify_image(Image.new('RGB', (20, 20)), .65)
                self.assertFalse(result['accepted'])
                self.assertIsNone(result['label'])
                self.assertEqual(result['candidate'], 'apple')
                self.assertEqual(result['score_kind'], 'model_score')
            finally:
                backend.close()
        self.assertEqual(self.screen_calls, [])

    def test_classifier_failure_closes_backend_before_screen_connection(self):
        loaded = Image.new('RGB', (48, 32))
        with self.fake_mediapipe(fail=True), patch.object(self.module, 'load_rgb', return_value=loaded), \
                patch.object(cv2, 'VideoCapture', side_effect=AssertionError('unexpected camera')):
            self.assertEqual(self.main(['--run', '--image', str(self.image_path)]), 1)
        self.assertEqual(self.backend_calls['closed'], 1)
        self.assertEqual(self.session_calls, [])
        with self.assertRaises(ValueError):
            loaded.getpixel((0, 0))

    def test_camera_window_x_exits_without_classifying(self):
        reads = []
        def read():
            reads.append(1)
            return True, np.zeros((32, 48, 3), np.uint8)
        cap = SimpleNamespace(isOpened=lambda: True, set=lambda *args: True,
                              read=read,
                              release=lambda: self.backend_calls.update(camera_released=True))
        with self.fake_mediapipe(), patch.object(cv2, 'VideoCapture', return_value=cap), \
                patch.object(cv2, 'imshow'), patch.object(cv2, 'destroyWindow'), \
                patch.object(cv2, 'waitKey', return_value=-1), patch.object(cv2, 'getWindowProperty', return_value=0):
            self.assertEqual(self.main(['--preview', '--duration', '.1']), 0)
        self.assertEqual(self.backend_calls['classified'], 0)
        self.assertEqual(len(reads), 1)
        self.assertTrue(self.backend_calls['camera_released'])

    def test_camera_space_classifies_once_and_releases_on_read_error(self):
        cap = SimpleNamespace(isOpened=lambda: True, set=lambda *args: True,
                              read=lambda: (True, np.zeros((32, 48, 3), np.uint8)),
                              release=lambda: self.backend_calls.update(camera_released=True))
        with self.fake_mediapipe(), patch.object(cv2, 'VideoCapture', return_value=cap), \
                patch.object(cv2, 'imshow'), patch.object(cv2, 'destroyWindow'), \
                patch.object(cv2, 'waitKey', side_effect=[32, ord('q')]):
            self.assertEqual(self.main(['--run']), 0)
        self.assertEqual(self.backend_calls['classified'], 1)
        self.assertTrue(self.backend_calls['camera_released'])
        self.assertEqual(len(self.screen_calls), 1)
        self.backend_calls['camera_released'] = False
        cap.read = lambda: (False, None)
        with self.fake_mediapipe(), patch.object(cv2, 'VideoCapture', return_value=cap), patch.object(cv2, 'destroyWindow'):
            self.assertEqual(self.main(['--preview']), 1)
        self.assertTrue(self.backend_calls['camera_released'])
        self.assertEqual(self.backend_calls['closed'], 2)

    def test_empty_and_invalid_model_scores_do_not_reuse_previous_labels(self):
        for score in (float('nan'), float('inf'), True, -.1, 1.1):
            with self.subTest(score=score), self.fake_mediapipe(score=score):
                backend = self.module.ImageClassifierBackend(self.model)
                try:
                    with self.assertRaises(ValueError):
                        backend.classify_image(Image.new('RGB', (20, 20)))
                finally:
                    backend.close()
        with self.fake_mediapipe(empty=True):
            backend = self.module.ImageClassifierBackend(self.model)
            try:
                self.assertIsNone(backend.classify_image(Image.new('RGB', (20, 20)))['label'])
            finally:
                backend.close()


if __name__ == '__main__':
    unittest.main()
