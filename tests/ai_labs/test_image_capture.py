"""Beginner image collection uses synthetic camera frames, never a device."""
import os
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import numpy as np
from ai_maker_labs.image import App


class ImageCaptureTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.environment=patch.dict(os.environ,{'AI_MAKER_LAB_WORKSPACE':self.folder.name}); self.environment.start()
        try: self.root=tk.Tk(); self.root.withdraw()
        except tk.TclError as error: self.environment.stop(); self.folder.cleanup(); self.skipTest(str(error))
        self.app=App(self.root); self.errors=[]
        self.dialog=patch('tkinter.messagebox.showerror',side_effect=lambda *a,**k:self.errors.append(a)); self.dialog.start()

    def tearDown(self):
        self.app.close()
        worker=getattr(self.app,'camera_worker',None)
        if worker: worker.join(2)
        if not self.app.closed: self.root.update()
        self.dialog.stop(); self.environment.stop(); self.folder.cleanup()

    def pump(self,condition,timeout=2):
        deadline=time.monotonic()+timeout
        while not condition() and time.monotonic()<deadline:
            self.root.update(); time.sleep(.01)
        self.assertTrue(condition()); self.assertEqual(self.errors,[])

    def test_manual_preview_collect_multiple_labels_and_groups(self):
        opened=[]; released=[]
        class Capture:
            def __init__(self,index): opened.append(index); self.number=0
            def isOpened(self): return True
            def set(self,*args): pass
            def read(self):
                time.sleep(.01); self.number+=1
                return True,np.full((64,64,3),self.number%255,dtype=np.uint8)
            def release(self): released.append(True)
        self.assertEqual(opened,[])
        self.assertIsNone(getattr(self.app,'camera_worker',None))
        with patch('cv2.VideoCapture',Capture),patch('tkinter.messagebox.askyesno',return_value=True):
            self.app.start_camera(); self.pump(lambda:self.app.current is not None)
            self.app.label.set('苹果'); self.app.capture_sample()
            # Wait for a different synthetic frame before taking another photo.
            old=self.app.current.tobytes(); self.pump(lambda:self.app.current.tobytes()!=old)
            self.app.capture_sample()
            self.app.label.set('梨'); self.app.capture_sample()
            old=self.app.current.tobytes(); self.pump(lambda:self.app.current.tobytes()!=old)
            self.app.capture_sample()
            self.assertEqual(len(self.app.dataset.rows),3)
            self.assertEqual([r['label'] for r in self.app.dataset.rows],['苹果','苹果','梨'])
            self.assertEqual(self.app.dataset.rows[0]['group'],self.app.dataset.rows[1]['group'])
            self.assertNotEqual(self.app.dataset.rows[1]['group'],self.app.dataset.rows[2]['group'])
            self.assertIn('3',self.app.sample_summary.get())
            self.app.stop_camera(); self.pump(lambda:not self.app.camera_running)
            self.assertEqual(released,[True]); self.assertEqual(opened,[0])
            self.assertTrue((self.app.workspace.path/'dataset'/'dataset.json').is_file())

    def test_close_waits_for_blocked_camera_release_and_cancels_after(self):
        reading=threading.Event(); gate=threading.Event(); releases=[]
        class Capture:
            def __init__(self,index): pass
            def isOpened(self): return True
            def set(self,*args): pass
            def read(self): reading.set(); gate.wait(2); return True,np.zeros((32,32,3),np.uint8)
            def release(self): releases.append(True)
        try:
            with patch('cv2.VideoCapture',Capture),patch('tkinter.messagebox.askyesno',return_value=True):
                self.app.start_camera(); self.assertTrue(reading.wait(1)); self.app.close()
                self.assertFalse(self.app.closed); self.assertEqual(self.root.winfo_exists(),1)
                self.assertIn('释放',self.app.status.get()); self.assertEqual(releases,[])
                gate.set(); self.pump(lambda:self.app.closed)
                self.assertEqual(releases,[True]); self.assertIsNone(self.app.after_id)
        finally: gate.set()

    def test_training_button_stops_preview_then_trains_real_dataset(self):
        releases=[]
        class Capture:
            def __init__(self,index): pass
            def isOpened(self): return True
            def set(self,*args): pass
            def read(self): time.sleep(.01); return True,np.zeros((32,32,3),np.uint8)
            def release(self): releases.append(True)
        self.app.dataset.demo(n=3); self.app.refresh(); self.app.epochs.set('1')
        with patch('cv2.VideoCapture',Capture),patch('tkinter.messagebox.askyesno',return_value=True):
            self.app.start_camera(); self.pump(lambda:self.app.current is not None)
            self.app.train(); self.pump(lambda:self.app.model is not None and not self.app.busy)
            self.assertEqual(releases,[True]); self.assertFalse(self.app.camera_running)
            self.assertEqual(self.app.report['split_counts'],[3,3,3])
            self.assertIn('训练好了',self.app.prediction.get())


if __name__=='__main__': unittest.main()
