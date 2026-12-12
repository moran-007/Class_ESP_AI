"""Offline classroom UI and hardware-plan invalidation; never opens a device."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import numpy as np


class VisualClassroomTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.environment=patch.dict(os.environ,{'AI_MAKER_LAB_WORKSPACE':self.folder.name})
        self.environment.start()
        try:
            self.root=tk.Tk();self.root.withdraw()
        except tk.TclError as error:
            self.environment.stop();self.folder.cleanup();self.skipTest(str(error))
        self.app=None

    def tearDown(self):
        if self.app is not None:self.app.close()
        try:self.root.destroy()
        except tk.TclError:pass
        self.environment.stop();self.folder.cleanup()

    def test_vision_demo_worker_selected_plan_and_parameter_invalidation(self):
        from ai_maker_labs import vision
        self.app=app=vision.App(self.root)
        self.assertEqual(app.workspace.path,Path(self.folder.name)/'vision')
        app.detect_once()
        self.assertFalse(app.task.daemon)
        deadline=time.monotonic()+3
        while app.running and time.monotonic()<deadline:
            self.root.update();time.sleep(.005)
        self.assertFalse(app.running)
        self.assertEqual(len(app.result[0]),5)
        with self.assertRaises(ValueError):app.hardware_plan()
        app.selected=0;plan=app.hardware_plan()
        self.assertEqual(plan['actions'][0]['action'],'light')
        context=app.hardware_context();app.filter.set('red')
        self.assertNotEqual(app.hardware_context(),context)
        self.assertIsNone(app.result)
        with self.assertRaises(ValueError):app.hardware_plan()

    def test_gesture_preview_threshold_mapping_staleness_and_source_invalidation(self):
        from ai_maker_labs import gesture
        self.app=app=gesture.App(self.root)
        self.assertEqual(app.workspace.path,Path(self.folder.name)/'gesture')
        self.assertIsNone(app.worker)
        app.load_demo();app.train_model()
        self.assertEqual(app.streak,3)
        app.mapping[app.stable]='开心';app.preview_action()
        self.assertEqual(app.hardware_plan()['actions'],[{'action':'face','expression':'happy'}])
        context=app.hardware_context();app.vote.set('0.7')
        self.assertIsNone(app.pending)
        self.assertNotEqual(context,app.hardware_context())
        with self.assertRaises(ValueError):app.hardware_plan()
        app.preview_action();app.mapping[app.stable]='蓝灯'
        with self.assertRaises(ValueError):app.hardware_plan()
        app.mapping[app.stable]='开心';app.preview_action()
        feature=app.current[1]
        app.source.set('mediapipe')
        self.assertIsNone(app.pending)
        with self.assertRaises(ValueError):app.hardware_plan()
        app.model=replace(app.model,source='mediapipe')
        app.current=(time.monotonic()-2,feature,False)
        with self.assertRaises(ValueError):app.hardware_plan()
        self.assertFalse(app.hardware_context()[-3])

    def test_camera_worker_releases_both_resources_without_real_capture(self):
        from ai_maker_labs import gesture
        self.app=app=gesture.App(self.root)
        stop=threading.Event();observed=[]
        class FakeLandmarker:
            def __init__(self,*args,**kwargs):observed.append(('asset',kwargs))
            def detect(self,rgb):return None,None,'mock no target'
            def close(self):observed.append('landmarker_closed')
        class FakeCapture:
            def __init__(self,*args):pass
            def isOpened(self):return True
            def set(self,*args):pass
            def read(self):stop.set();return True,np.zeros((8,8,3),np.uint8)
            def release(self):observed.append('camera_released')
        with patch.object(gesture,'Landmarker',FakeLandmarker),patch('cv2.VideoCapture',FakeCapture):
            worker=threading.Thread(target=app.camera_loop,args=(12,stop,'hand',0,.5,'trusted.task'),daemon=False)
            worker.start();worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(observed[-2:],['camera_released','landmarker_closed'])
        self.assertEqual(observed[0][1],{'model_path':'trusted.task','trusted':True})
        self.assertEqual(app.q.get_nowait()[:2],(12,'frame'))

    def test_stopped_generation_and_late_frames_cannot_restore_gesture_plan(self):
        from ai_maker_labs import gesture
        self.app=app=gesture.App(self.root)
        app.load_demo();app.train_model();app.mapping[app.stable]='蓝灯';app.preview_action()
        old=app.generation;app.stop_camera()
        app.running=True;app.q.put((old,'frame',(np.zeros((8,8,3),np.uint8),None,None,'old',time.monotonic())))
        app.tick()
        self.assertIsNone(app.current);self.assertIsNone(app.pending)
        app.receive(np.zeros((8,8,3),np.uint8),None,None,'late',time.monotonic()-2)
        self.assertEqual(app.streak,0)


if __name__=='__main__':unittest.main()
