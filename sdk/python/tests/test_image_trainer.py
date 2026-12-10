"""Actual classroom NPZ training/import plus synthetic camera collection only."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ai_robot import ImageTrainer, Vision, recognize_image


class LazyTrainingTests(unittest.TestCase):
    def test_public_import_stays_lean(self):
        completed=subprocess.run([sys.executable,'-I','-c',
            "import sys; from ai_robot import ImageTrainer, Vision; assert not {'numpy','PIL','cv2','mediapipe'}.intersection(sys.modules)"],
            capture_output=True,text=True)
        self.assertEqual(completed.returncode,0,completed.stderr)


@unittest.skipUnless(importlib.util.find_spec('numpy') and importlib.util.find_spec('PIL'),
                     'optional image dependencies')
class ImageTrainerTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from PIL import Image
        from ai_robot.learning import image
        self.np,self.Image,self.image=np,Image,image
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name)

    def test_actual_training_exports_compatible_model_and_vision_uses_it_without_mediapipe(self):
        dataset=self.image.Dataset(self.root/'samples');dataset.demo(n=5)
        model_path=self.root/'trained.npz';report_path=self.root/'trained-report.json'
        with ImageTrainer(dataset.root) as trainer:
            report=trainer.train(model_path,report_path=report_path,epochs=3,roi=75,threshold=0,margin=0)
        self.assertEqual(report['split_counts'],[9,3,3])
        self.assertFalse(report['physical_verified'])
        self.assertEqual(json.loads(report_path.read_text(encoding='utf-8'))['model_file'],'trained.npz')
        source=self.image.image_read(dataset.path(dataset.rows[0]))
        self.addCleanup(source.close)
        reference=self.image.Model.load(model_path)
        with self.image.crop_roi(source,reference.roi) as cropped:
            scores=reference.forward(self.image.Extractor(reference.mode).one(cropped))[0]
        expected=self.image.decide(reference.labels,scores,reference.threshold,reference.margin)
        with patch('ai_robot.vision._framework',side_effect=AssertionError('classroom lite needs no MediaPipe')), \
                Vision(image_model=model_path) as ai:
            result=ai.image(source,min_score=0)
            try:
                self.assertEqual(result['label'],expected['label'])
                self.assertAlmostEqual(result['score'],expected['score'])
                self.assertEqual(result['roi'],75)
                self.assertEqual(result['image'].size,source.size)
                self.assertEqual(result['image'].tobytes(),source.tobytes())
                self.assertTrue(result['static']);self.assertIsNone(result['captured_at'])
                self.assertEqual(result['model_id'],'AI-Maker-lite-NPZ')
            finally: result['image'].close()

    def test_saved_rejection_threshold_margin_and_background_cannot_be_silently_weakened(self):
        arrays=dict(mean=self.np.zeros(76),std=self.np.ones(76),w1=self.np.zeros((76,64)),
                    b1=self.np.zeros(64),w2=self.np.zeros((64,2)))
        source=self.Image.new('RGB',(20,30),'red');self.addCleanup(source.close)
        path=self.root/'model.npz'
        model=self.image.Model('lite',['甲','乙'],b2=self.np.array([.2,0]),threshold=.7,margin=.3,roi=60,**arrays)
        model.save(path)
        result=recognize_image(source,image_model=path,min_score=0)
        try:
            self.assertFalse(result['accepted']);self.assertIsNone(result['label'])
            self.assertEqual(result['threshold'],.7);self.assertEqual(result['margin'],.3)
            self.assertEqual(result['roi'],60)
        finally: result['image'].close()
        self.image.Model('lite',['背景/未知','甲'],b2=self.np.array([10,0]),threshold=0,margin=0,**arrays).save(path)
        result=recognize_image(source,image_model=path,min_score=0)
        try:
            self.assertFalse(result['accepted']);self.assertEqual(result['reason'],'背景类别')
        finally: result['image'].close()

    def test_model_free_capture_returns_caller_image_and_release_is_owned(self):
        owner=self;captures=[]
        class Capture:
            def __init__(self,*args):self.released=0;captures.append(self)
            def isOpened(self):return True
            def set(self,*args):pass
            def read(self):return True,owner.np.full((5,8,3),[0,0,255],dtype=owner.np.uint8)
            def release(self):self.released+=1
        backend=SimpleNamespace(VideoCapture=Capture,CAP_DSHOW=1,CAP_ANY=0,CAP_PROP_FRAME_WIDTH=3,
            CAP_PROP_FRAME_HEIGHT=4,CAP_PROP_BUFFERSIZE=38,COLOR_BGR2RGB=1,
            cvtColor=lambda a,code:owner.np.ascontiguousarray(a[:,:,::-1]))
        with patch.dict(sys.modules,{'cv2':backend}), \
                patch('ai_robot.vision._framework',side_effect=AssertionError('no model for capture')):
            with Vision(model_dir=self.root/'missing') as ai: image=ai.capture()
        try:self.assertEqual(image.getpixel((0,0)),(255,0,0))
        finally:image.close()
        self.assertEqual(captures[0].released,1)

    def test_capture_groups_burst_dedup_and_cancellation_preserve_saved_data(self):
        with ImageTrainer(self.root/'data') as trainer:
            counter=[0]
            def capture():
                counter[0]+=1
                return self.Image.new('RGB',(8,8),(counter[0],0,0))
            with patch.object(trainer._vision,'capture',side_effect=capture):
                first=trainer.capture('甲',count=3,interval=0)
                second=trainer.capture('甲',count=2,interval=0)
                self.assertEqual((first['added'],second['added']),(3,2))
                self.assertNotEqual(first['group'],second['group'])
                self.assertEqual({r['group'] for r in trainer.rows[:3]},{first['group']})
                with self.assertRaises(ValueError):trainer.capture('乙',group=first['group'])
                checks=iter([False,False,True])
                with self.assertRaises(InterruptedError):
                    trainer.capture('乙',count=3,interval=0,cancelled=lambda:next(checks))
            self.assertEqual(len(trainer.rows),6)
            self.assertEqual(len(list((trainer.root/'images').glob('*.png'))),6)
            changed=trainer.rows;changed[0]['label']='修改快照'
            self.assertEqual(trainer.rows[0]['label'],'甲')

    def test_add_keeps_input_owned_and_failed_training_does_not_replace_existing_model(self):
        source=self.Image.new('RGB',(15,10),'blue');self.addCleanup(source.close)
        with ImageTrainer(self.root/'data') as trainer:
            self.assertTrue(trainer.add(source,'甲',group='batch-1'))
            self.assertFalse(trainer.add(source,'甲',group='batch-2'))
            self.assertEqual(source.getpixel((0,0)),(0,0,255))
            trainer.dataset.delete(0)  # This test's temporary one-off class is not a training class.
            trainer.dataset.demo(n=3)
            target=self.root/'existing.npz';target.write_bytes(b'original')
            with self.assertRaises(InterruptedError):trainer.train(target,epochs=1,cancelled=lambda:True)
            self.assertEqual(target.read_bytes(),b'original')
            with self.assertRaises(ValueError):trainer.add(None,'甲')
            with self.assertRaises(ValueError):trainer.capture('甲',count=True)
            with self.assertRaises(ValueError):trainer.capture('甲',interval=float('nan'))
        with self.assertRaises(RuntimeError):trainer.add(source,'甲')

    def test_export_report_cannot_overwrite_model_or_dataset_manifest(self):
        with ImageTrainer(self.root/'data') as trainer:
            trainer.dataset.demo(n=3)
            before=trainer.dataset.manifest.read_bytes()
            target=self.root/'model.npz'
            for report_path in (target,trainer.dataset.manifest):
                with self.subTest(report_path=report_path), self.assertRaises(ValueError):
                    trainer.train(target,report_path=report_path,epochs=1)
                self.assertEqual(trainer.dataset.manifest.read_bytes(),before)
                self.assertFalse(target.exists())


if __name__=='__main__':unittest.main()
