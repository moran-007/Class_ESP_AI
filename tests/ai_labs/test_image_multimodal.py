"""Hidden Tk workflows use synthetic pixels/audio and synthetic gateway replies."""
import json
import os
from pathlib import Path
import queue
import tempfile
import threading
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from ai_maker_labs import image, multimodal
from ai_robot import AudioClip


class NewLabGuiTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.environment=patch.dict(os.environ,{'AI_MAKER_LAB_WORKSPACE':self.directory.name})
        self.environment.start()
        try: self.root=tk.Tk(); self.root.withdraw()
        except tk.TclError as error:
            self.environment.stop(); self.directory.cleanup(); self.skipTest(str(error))
        self.errors=[]
        self.dialog=patch('tkinter.messagebox.showerror',side_effect=lambda *args,**kwargs:self.errors.append(args))
        self.dialog.start(); self.app=None

    def tearDown(self):
        if self.app: self.app.close()
        else: self.root.destroy()
        self.dialog.stop(); self.environment.stop(); self.directory.cleanup()

    def wait(self):
        deadline=time.monotonic()+12
        while self.app.busy and time.monotonic()<deadline:
            self.root.update(); time.sleep(.01)
        self.assertFalse(self.app.busy,'background task did not finish')
        self.assertEqual(self.errors,[])

    def test_image_collect_train_predict_save(self):
        self.app=image.App(self.root); app=self.app
        app.demo(); self.assertEqual(len(app.dataset.rows),45)
        app.split(); app.epochs.set('2'); app.threshold.set('0'); app.margin.set('0')
        app.train(); self.wait()
        self.assertEqual(app.report['split_counts'],[27,9,9])
        app.set_current(image.core.image_read(app.dataset.path(app.dataset.rows[0])))
        app.predict(); self.wait()
        self.assertTrue(app.result['accepted'])
        self.assertEqual(app.hardware_plan()['actions'][0]['action'],'light')
        path=Path(self.directory.name)/'model.npz'
        with patch('ai_maker_labs.image.filedialog.asksaveasfilename',return_value=str(path)):
            app.save_model()
        self.assertEqual(image.core.Model.load(path).roi,75)
        app.result['accepted']=False
        with self.assertRaises(ValueError): app.hardware_plan()

    def test_multimodal_offline_and_teacher_confirmation_recheck(self):
        self.app=multimodal.App(self.root); app=self.app
        app.set_frame(multimodal.vision.demo_frame(),'合成演示')
        app.detect(); self.wait()
        self.assertEqual(sum(app.visual['counts'].values()),5)
        app.set_audio(multimodal.sound.synth('clap',np.random.default_rng(99)),'合成演示')
        app.train_sound(); self.wait(); app.classify_sound(); app.local()
        self.assertIn('固定模板',app.answer.get('1.0','end'))
        self.assertEqual(app.hardware_plan()['actions'][0]['color'],'blue')
        app.ask(True)
        with self.assertRaises(ValueError): app.send_preview()
        submitted=[]
        class Gateway:
            def __init__(self,*args,**kwargs): pass
            def ask(self,text,**kwargs): submitted.append(text); return '合成网关回复'
        app.cloud_enabled.set(True); app.ask(True)
        def mutate(*args,**kwargs): app.question.set('确认期间变化'); return True
        with patch('ai_maker_labs.multimodal.Gateway',Gateway), patch('ai_maker_labs.multimodal.messagebox.askyesno',side_effect=mutate):
            with self.assertRaises(ValueError): app.send_preview()
        self.assertEqual(submitted,[])
        app.ask(True)
        with patch('ai_maker_labs.multimodal.Gateway',Gateway), patch('ai_maker_labs.multimodal.messagebox.askyesno',return_value=True):
            app.send_preview(); self.wait()
        self.assertEqual(len(submitted),1)
        self.assertIn('sound_classification',submitted[0]); self.assertNotIn('images',submitted[0])
        self.assertEqual(app.attempts,1)
        clip=AudioClip(bytes(16000*2))
        app.receive_audio_clip(clip)
        self.assertEqual(app.audio_source,'真实ESP32麦克风')
        self.assertEqual(len(app.audio),16000)

    def test_multimodal_cancel_drops_late_generation(self):
        self.app=multimodal.App(self.root); app=self.app
        release=threading.Event(); results=[]
        app.run(lambda:(release.wait(2),'late')[1],results.append,'synthetic waiting')
        app.stop(); release.set(); self.wait()
        self.assertEqual(results,[])

    def test_close_cancels_poll_and_waits_for_worker_release(self):
        self.app=multimodal.App(self.root); app=self.app
        release=threading.Event(); before=set(threading.enumerate())
        app.run(lambda:release.wait(2),lambda value:None,'synthetic resource')
        worker=next(t for t in threading.enumerate() if t not in before)
        try:
            self.assertFalse(worker.daemon,'resource cleanup must survive GUI close')
            with patch.object(self.root,'after_cancel',wraps=self.root.after_cancel) as cancel:
                app.close()
                self.assertTrue(cancel.called)
            self.assertTrue(app.cancel.is_set())
            self.assertTrue(worker.is_alive())
        finally: release.set(); worker.join(2)

    def test_record_close_and_stop_release_only_owned_stream(self):
        self.app=multimodal.App(self.root); app=self.app; app.duration.set('10')
        started=threading.Event(); legacy_release=threading.Event(); streams=[]; events=[]
        class CallbackStop(Exception): pass
        class Stream:
            def __init__(self,**kwargs):
                self.callback=kwargs['callback']; self.running=threading.Event(); self.frames=0
                self.stop_count=self.close_count=0; streams.append(self)
            def __enter__(self):
                self.running.set()
                def produce():
                    started.set()
                    while self.running.is_set():
                        try: self.callback(np.zeros((160,1),np.float32),160,None,None); self.frames+=160
                        except CallbackStop: break
                        time.sleep(.005)
                self.thread=threading.Thread(target=produce,daemon=False); self.thread.start(); return self
            def __exit__(self,*args):
                self.stop_count+=1; self.running.clear(); self.thread.join(1)
                self.close_count+=1; events.append('stream_closed')
        def legacy_rec(*args,**kwargs):
            started.set(); legacy_release.wait(2); return np.zeros((160000,1),np.float32)
        backend=SimpleNamespace(InputStream=Stream,CallbackStop=CallbackStop,
                                query_devices=lambda *args:{'default_samplerate':16000},rec=legacy_rec,
                                stop=lambda:events.append('GLOBAL_STOP_MUST_NOT_RUN'))
        try:
            with patch.dict('sys.modules',{'sounddevice':backend}), patch('ai_maker_labs.multimodal.messagebox.askyesno',return_value=True):
                app.record(); self.assertTrue(started.wait(1))
                app.stop(); self.wait()
                self.assertEqual(len(streams),1)
                self.assertEqual((streams[0].stop_count,streams[0].close_count),(1,1))
                self.assertIsNone(app.audio)
                captured=streams[0].frames; time.sleep(.03); self.assertEqual(streams[0].frames,captured)
                started.clear(); app.record(); self.assertTrue(started.wait(1))
                app.close()
                self.assertFalse(app.closed,'window must stay while the capture owner is releasing')
                self.assertIn('释放采集设备',app.status.get())
                self.wait()
                self.assertTrue(app.closed)
                self.assertEqual((streams[1].stop_count,streams[1].close_count),(1,1))
                self.assertNotIn('GLOBAL_STOP_MUST_NOT_RUN',events)
        finally:
            legacy_release.set()
            if app.worker: app.worker.join(2)
            for stream in streams:
                stream.running.clear()
                if hasattr(stream,'thread'): stream.thread.join(1)

    def test_camera_close_keeps_window_until_capture_finally_releases(self):
        self.app=multimodal.App(self.root); app=self.app
        reading=threading.Event(); release_read=threading.Event(); released=[]
        class Capture:
            def __init__(self,*args): pass
            def isOpened(self): return True
            def read(self): reading.set(); release_read.wait(2); return True,np.zeros((8,8,3),np.uint8)
            def release(self): released.append('released')
        try:
            with patch('ai_maker_labs.multimodal.cv2.VideoCapture',Capture), patch('ai_maker_labs.multimodal.messagebox.askyesno',return_value=True):
                app.camera(); self.assertTrue(reading.wait(1)); app.close()
                self.assertFalse(app.closed)
                self.assertEqual(self.root.winfo_exists(),1)
                self.assertIn('释放采集设备',app.status.get())
                self.assertEqual(released,[])
                self.root.update()
                release_read.set(); self.wait()
                self.assertTrue(app.closed)
                self.assertEqual(released,['released'])
                self.assertIsNone(app.frame)
        finally:
            release_read.set()
            if app.worker: app.worker.join(2)

    def test_capture_release_failure_is_not_reported_as_success_after_cancel(self):
        self.app=multimodal.App(self.root); app=self.app; app.duration.set('10')
        entered=threading.Event()
        class Stream:
            def __init__(self,**kwargs): pass
            def __enter__(self): entered.set(); return self
            def __exit__(self,*args): raise RuntimeError('synthetic stream close failure')
        backend=SimpleNamespace(InputStream=Stream,query_devices=lambda *args:{'default_samplerate':16000})
        with patch.dict('sys.modules',{'sounddevice':backend}), patch('ai_maker_labs.multimodal.messagebox.askyesno',return_value=True):
            app.record(); self.assertTrue(entered.wait(1)); app.stop(); self.wait()
            self.assertIn('释放状态',app.status.get())
            self.assertNotIn('设备已释放',app.status.get())
            entered.clear(); app.record(); self.assertTrue(entered.wait(1)); app.close()
            with self.assertWarnsRegex(RuntimeWarning,'释放状态未确认'):
                self.wait()
            self.assertTrue(app.closed)


if __name__=='__main__': unittest.main()
