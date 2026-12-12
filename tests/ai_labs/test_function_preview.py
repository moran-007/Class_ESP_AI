"""Recognition preview uses only synthetic images and its own Tk window."""
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image
from ai_robot.vision_preview import RecognitionPreview


class FunctionPreviewTests(unittest.TestCase):
    def setUp(self):
        self.preview=None; self.images=[]
        try: self.other=tk.Tk(); self.other.withdraw()
        except tk.TclError as error: self.skipTest(str(error))

    def tearDown(self):
        if self.preview: self.preview.close()
        for image in self.images: image.close()
        self.other.destroy()

    def make(self,title='AI识别测试'):
        factory=tk.Tk
        def hidden():
            window=factory(); window.withdraw(); return window
        with patch('tkinter.Tk',side_effect=hidden): self.preview=RecognitionPreview(title)
        return self.preview

    def test_example_title_with_exit_key_slash_is_accepted(self):
        preview=self.make('图像识别：Q/Esc退出')
        self.assertEqual(preview.window.title(),'图像识别：Q/Esc退出')
        self.assertTrue(preview.wait(0))

    def result(self,**values):
        image=Image.new('RGB',(1600,1200),(30,60,90)); self.images.append(image)
        return dict(image=image,name='张开手掌',label='Open_Palm',candidate='Open_Palm',
                    score=.93,accepted=True,reason='',points=None,**values)

    def test_real_widgets_show_chinese_and_resize_independent_image(self):
        preview=self.make(); result=self.result(); original=result['image'].tobytes()
        self.assertTrue(preview.show(result))
        self.assertEqual(preview.values['name'].get(),'张开手掌')
        self.assertEqual(preview.values['label'].get(),'Open_Palm')
        self.assertIn('已识别',preview.values['accepted'].get())
        self.assertIn('0.930',preview.values['score'].get())
        self.assertEqual(preview.values['candidate'].get(),'Open_Palm')
        self.assertEqual(preview._display_image.size,(800,600))
        self.assertTrue(preview.image_view.cget('image'))
        self.assertEqual(result['image'].size,(1600,1200))
        self.assertEqual(result['image'].tobytes(),original)
        preview.close()
        self.assertEqual(result['image'].getpixel((0,0)),(30,60,90))
        self.assertEqual(self.other.winfo_exists(),1)

    def test_rejection_candidate_and_invalid_points_are_not_accepted(self):
        preview=self.make(); result=self.result()
        result.update(label=None,name=None,accepted=False,reason='below_threshold',score=.4)
        preview.show(result)
        self.assertIn('拒识',preview.values['accepted'].get())
        self.assertIn('below_threshold',preview.values['reason'].get())
        self.assertEqual(preview.values['candidate'].get(),'Open_Palm')
        result.update(label='Open_Palm',name='张开手掌',accepted=True,reason='',points=[(.2,.2)]*20)
        preview.show(result)
        self.assertIn('拒识',preview.values['accepted'].get())
        self.assertIn('关键点',preview.values['reason'].get())
        self.assertEqual(result['accepted'],True)

    def test_valid_landmarks_draw_only_on_display_copy(self):
        preview=self.make(); result=self.result(); original=result['image'].tobytes()
        result['points']=[(.1+i*.035,.2+i*.02) for i in range(21)]
        preview.show(result)
        self.assertEqual(result['image'].tobytes(),original)
        self.assertNotEqual(preview._display_image.getpixel((80,120)),(30,60,90))

    def test_wait_processes_close_and_never_reopens(self):
        preview=self.make(); result=self.result(); preview.show(result)
        preview.window.after(20,preview.close)
        start=time.monotonic(); self.assertFalse(preview.wait(2))
        self.assertLess(time.monotonic()-start,.3)
        with patch('tkinter.Tk',side_effect=AssertionError('must not reopen')):
            self.assertFalse(preview.show(result)); self.assertFalse(preview.wait(0)); preview.close()
        self.assertEqual(self.other.winfo_exists(),1)

    def test_q_escape_and_window_manager_callbacks_close_only_owned_window(self):
        preview=self.make()
        # Evaluate registered Tk callback commands, rather than calling close
        # directly: hidden windows do not receive OS keyboard focus.
        for sequence in ('<KeyPress-q>','<KeyPress-Q>','<Escape>'):
            if preview.closed: preview=self.make()
            script=preview.window.bind(sequence)
            self.assertTrue(script)
            command=script.split('[',1)[1].split()[0]
            preview.window.tk.call(command)
            self.assertTrue(preview.closed)
            self.assertFalse(preview.wait(0))
            self.assertEqual(self.other.winfo_exists(),1)
        preview=self.make(); command=preview.window.protocol('WM_DELETE_WINDOW')
        preview.window.tk.call(command)
        self.assertTrue(preview.closed)

    def test_wait_and_thread_boundaries(self):
        preview=self.make()
        for seconds in (True,-1,3601,float('nan'),float('inf'),'1',10**1000):
            with self.subTest(seconds=seconds),self.assertRaises(ValueError): preview.wait(seconds)
        failures=[]
        def worker():
            for function in (lambda:RecognitionPreview(),lambda:preview.show({}),lambda:preview.wait(0),preview.close):
                try: function()
                except RuntimeError as error: failures.append(str(error))
        thread=threading.Thread(target=worker); thread.start(); thread.join(1)
        self.assertFalse(thread.is_alive()); self.assertEqual(len(failures),4)
        self.assertFalse(preview.closed)

    def test_invalid_scores_and_points_cannot_be_accepted(self):
        preview=self.make(); result=self.result()
        for score in (True,10**1000,float('nan'),float('inf'),-.1):
            result['score']=score
            with self.subTest(score=score),self.assertRaises(ValueError): preview.show(result)
        result['score']=.9
        for points in ([('0',.2)]*21,[(10**1000,.2)]*21,[(float('nan'),.2)]*21,[(True,.2)]*21):
            result['points']=points
            self.assertTrue(preview.show(result))
            self.assertIn('拒识',preview.values['accepted'].get())

    def test_ui_initialization_failure_cleans_up_its_root(self):
        created=[]; factory=tk.Tk
        def hidden():
            window=factory(); window.withdraw(); created.append(window); return window
        with patch('tkinter.Tk',side_effect=hidden),patch('tkinter.ttk.Label',side_effect=tk.TclError('synthetic build failure')):
            with self.assertRaisesRegex(RuntimeError,'预览窗口'): RecognitionPreview()
        self.assertEqual(len(created),1)
        with self.assertRaises(tk.TclError): created[0].winfo_exists()
        self.assertEqual(self.other.winfo_exists(),1)


class PreviewImportTests(unittest.TestCase):
    def test_module_import_is_lazy(self):
        code="import ai_robot.vision_preview; import sys; assert not {'tkinter','PIL','cv2','mediapipe'} & set(sys.modules)"
        subprocess.run([sys.executable,'-c',code],env=os.environ.copy(),check=True,capture_output=True,text=True)


if __name__=='__main__': unittest.main()
