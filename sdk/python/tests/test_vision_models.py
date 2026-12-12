"""Explicit model setup preserves files and never downloads on a check."""
import hashlib
import io
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from ai_robot import vision_models


class VisionModelTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name)
        self.data=b'bounded fixed model data'
        self.spec=dict(file='model.task',bytes=len(self.data),sha256=hashlib.sha256(self.data).hexdigest(),
                       url='https://storage.googleapis.com/test-fixture')
        self.models=patch.object(vision_models,'MODELS',(self.spec,)); self.models.start(); self.addCleanup(self.models.stop)

    def test_explicit_setup_and_cached_check_are_offline_after_preparation(self):
        with patch.object(vision_models.urllib.request,'urlopen',return_value=io.BytesIO(self.data)):
            report=vision_models.prepare_vision_models(self.root)
        self.assertTrue(report[0]['valid'])
        with patch.object(vision_models.urllib.request,'urlopen',side_effect=AssertionError('no network')):
            self.assertTrue(vision_models.check_vision_models(self.root)[0]['valid'])
            self.assertTrue(vision_models.prepare_vision_models(self.root)[0]['valid'])
        self.assertEqual([p.name for p in self.root.iterdir()],['model.task'])

    def test_bad_download_and_existing_different_file_are_preserved(self):
        with patch.object(vision_models.urllib.request,'urlopen',return_value=io.BytesIO(b'bad')):
            with self.assertRaises(ValueError): vision_models.prepare_vision_models(self.root)
        self.assertEqual(list(self.root.iterdir()),[])
        target=self.root/'model.task'; target.write_bytes(b'user file')
        with patch.object(vision_models.urllib.request,'urlopen',side_effect=AssertionError('do not replace')):
            self.assertFalse(vision_models.check_vision_models(self.root)[0]['valid'])
            with self.assertRaises(ValueError): vision_models.prepare_vision_models(self.root)
        self.assertEqual(target.read_bytes(),b'user file')

    def test_concurrent_preparation_publishes_one_complete_file(self):
        barrier=threading.Barrier(2); errors=[]; reports=[]
        def response(*args,**kwargs):
            barrier.wait(timeout=3)
            return io.BytesIO(self.data)
        def work():
            try: reports.append(vision_models.prepare_vision_models(self.root))
            except Exception as error: errors.append(error)
        with patch.object(vision_models.urllib.request,'urlopen',side_effect=response):
            threads=[threading.Thread(target=work) for _ in range(2)]
            for thread in threads: thread.start()
            for thread in threads: thread.join(4)
        self.assertEqual(errors,[])
        self.assertEqual(len(reports),2)
        self.assertEqual((self.root/'model.task').read_bytes(),self.data)
        self.assertEqual([p.name for p in self.root.iterdir()],['model.task'])

    def test_competing_publication_between_check_and_exists_is_reused(self):
        original=vision_models._valid
        first=True
        def publish(path,spec):
            nonlocal first
            if first:
                first=False
                path.write_bytes(self.data)  # Another preparer has just published it.
                return False
            return original(path,spec)
        with patch.object(vision_models,'_valid',side_effect=publish), \
                patch.object(vision_models.urllib.request,'urlopen',side_effect=AssertionError('reuse complete file')):
            self.assertTrue(vision_models.prepare_vision_models(self.root)[0]['valid'])

    def test_installed_model_works_without_a_personal_cache_or_network(self):
        bundle = self.root / 'bundle'
        bundle.mkdir()
        (bundle / self.spec['file']).write_bytes(self.data)
        destination = self.root / 'teacher-copy'
        with patch.object(vision_models, '_BUNDLED_DIRECTORY', bundle), \
                patch.dict(vision_models.os.environ, {}, clear=True), \
                patch.object(vision_models.urllib.request, 'urlopen', side_effect=AssertionError('no network')):
            self.assertEqual(vision_models.model_directory(), bundle)
            self.assertEqual(vision_models.pretrained_bytes(bundle, self.spec['file']), self.data)
            self.assertTrue(vision_models.prepare_vision_models()[0]['valid'])
            self.assertTrue(vision_models.prepare_vision_models(destination)[0]['valid'])
            self.assertEqual((destination / self.spec['file']).read_bytes(), self.data)
            with patch.dict(vision_models.os.environ, AI_MAKER_MODEL_DIR=str(destination)):
                self.assertEqual(vision_models.model_directory(), destination)
                self.assertEqual(vision_models.model_directory(bundle), bundle)

    def test_damaged_installed_model_is_rejected(self):
        bundle = self.root / 'bundle'
        bundle.mkdir()
        path = bundle / self.spec['file']
        path.write_bytes(b'x' * len(self.data))
        with patch.object(vision_models, '_BUNDLED_DIRECTORY', bundle), \
                patch.object(vision_models.urllib.request, 'urlopen', side_effect=AssertionError('no network')):
            self.assertFalse(vision_models.check_vision_models(bundle)[0]['valid'])
            with self.assertRaisesRegex(ValueError, '完整性校验失败'):
                vision_models.pretrained_bytes(bundle, self.spec['file'])
            with self.assertRaises(ValueError):
                vision_models.prepare_vision_models(self.root / 'copy')
            self.assertEqual(path.read_bytes(), b'x' * len(self.data))


if __name__=='__main__': unittest.main()
