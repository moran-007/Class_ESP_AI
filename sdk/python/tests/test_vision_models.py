"""Explicit model setup preserves files and never downloads on a check."""
from contextlib import contextmanager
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


if __name__=='__main__': unittest.main()
