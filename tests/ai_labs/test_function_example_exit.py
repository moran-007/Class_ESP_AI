"""Q/Esc/X exit from a preview prevents the next display/RGB action."""
from pathlib import Path
import runpy
import unittest


class FunctionExampleExitTests(unittest.TestCase):
    def test_preview_exit_breaks_before_device_actions_and_releases_image(self):
        from PIL import Image
        for name in ('45_image_function.py','46_gesture_function.py'):
            with self.subTest(example=name):
                events=[]; images=[]
                class Part:
                    def set(self,**kwargs): events.append('setup')
                    def image(self,*args): events.append('image_output')
                    def fill(self,*args): events.append('fill_output')
                    def text(self,*args,**kwargs): events.append('text_output')
                    def color(self,*args): events.append('color_output')
                class Device:
                    def __init__(self,**kwargs): self.display=self.led=Part()
                    def __enter__(self): return self
                    def __exit__(self,*args): events.append('device_closed')
                    def start(self): events.append('start')
                class Source:
                    def __enter__(self): return self
                    def __exit__(self,*args): events.append('recognizer_closed')
                    def result(self):
                        image=Image.new('RGB',(32,32),'blue');images.append(image)
                        return dict(label='Thumb_Up',name='点赞',accepted=True,score=.9,image=image,reason='')
                    def image(self): return self.result()
                    def gesture(self): return self.result()
                    def preview(self,*args,**kwargs): return False
                    def preview_wait(self,*args): raise AssertionError('exit should already have broken the loop')
                path=Path(__file__).resolve().parents[2]/'examples/portable/ai_labs'/name
                module=runpy.run_path(str(path))
                module['main'].__globals__.update(Vision=Source,Robot=Device)
                module['main']()
                self.assertEqual(events,['setup','start','device_closed','recognizer_closed'])
                self.assertEqual(len(images),1)
                with self.assertRaises(ValueError): images[0].getpixel((0,0))


if __name__=='__main__': unittest.main()
