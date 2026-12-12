"""Short learner programs branch on returned labels and use the real C++ core."""
import importlib.util
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from ai_robot import Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE') and importlib.util.find_spec('PIL'),
                     'needs production native core and Pillow')
class VisionFunctionNativeTests(unittest.TestCase):
    def test_portable_if_examples_use_return_values_for_screen_and_rgb(self):
        from PIL import Image
        for name,labels in [('45_image_function.py',['banana','apple',None]),
                            ('46_gesture_function.py',['Thumb_Up','Open_Palm',None])]:
            with self.subTest(example=name), tempfile.TemporaryDirectory() as directory:
                wire=ProcessTransport(os.environ['AI_MAKER_NATIVE'],str(Path(directory)/'device.json'))
                observed=[]; images=[]; robots=[]; index=0
                class Source:
                    def __enter__(self): return self
                    def __exit__(self,*args): pass
                    def result(self):
                        nonlocal index
                        label=labels[index%len(labels)]; index+=1
                        image=Image.new('RGB',(160,120),'blue'); images.append(image)
                        return dict(label=label,name=label,score=.9 if label else None,reason='' if label else 'unknown',
                                    accepted=label is not None,image=image)
                    def image(self): return self.result()
                    def gesture(self): return self.result()
                    def preview(self,result,**kwargs): return True
                    def preview_wait(self,seconds):
                        observed.append(robots[-1].get_status())
                        return True
                def factory(**kwargs):
                    robot=Robot(transport=wire,heartbeat_interval=None,timeout=5)
                    # Observe each branch before the next iteration/close clears it.
                    robot.wait=lambda seconds:observed.append(robot.get_status())
                    robots.append(robot)
                    return robot
                try:
                    path=Path(__file__).resolve().parents[3]/'examples/portable/ai_labs'/name
                    module=runpy.run_path(str(path))
                    # Learners may change the example duration; exercise exactly
                    # the three meaningful branches with a local range fixture.
                    module['main'].__globals__.update(Vision=Source,Robot=factory,range=lambda count:range(3))
                    with redirect_stdout(io.StringIO()): module['main']()
                    self.assertEqual(len(observed),3)
                    first=observed[0]
                    self.assertEqual((first['display']['panel'],first['display']['width'],first['display']['height']),
                                     ('st7789_240x320',320,240))
                    self.assertEqual(first['led']['green' if name.startswith('46') else 'red'],16)
                    self.assertTrue(all(observed[2]['led'][color]==0 for color in ('red','green','blue')))
                    for image in images:
                        with self.assertRaises(ValueError): image.getpixel((0,0))
                finally:
                    wire.close()


if __name__=='__main__': unittest.main()
