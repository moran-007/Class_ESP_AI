"""Module test routing/stability, using synthetic results and no real devices."""
import argparse
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

FOLDER = Path(__file__).resolve().parents[1] / 'modules/pc_vision_screen'


def load(name):
    spec = importlib.util.spec_from_file_location('pc_module_'+name, FOLDER/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys,'path',[str(FOLDER),*sys.path]):
        spec.loader.exec_module(module)
    return module


class Display:
    def __init__(self): self.calls=[]
    def set(self,**kwargs): self.calls.append(('set',kwargs))
    def fill(self,*args): self.calls.append(('fill',args))
    def text(self,text,**kwargs): self.calls.append(('text',text,kwargs))
    def image(self,image): self.calls.append(('image',image.size))


class Robot:
    def __init__(self,**kwargs): self.display=Display(); self.closed=False
    def __enter__(self): return self
    def __exit__(self,*args): self.closed=True
    def get_info(self): return {'capabilities':{'display':True,'display_bitmap':True,'session_pin_claims':True}}
    def get_status(self): return {'display':{'active':True,'width':320,'height':240}}
    def start(self): pass


class PcScreenTests(unittest.TestCase):
    def setUp(self): self.common=load('common')

    def test_existing_seven_pin_preset_and_no_hardware_in_preview(self):
        options=SimpleNamespace(run=False,mode='text',port='COM5')
        with self.common.screen_session(options,robot_factory=lambda **kw:self.fail('unexpected USB')) as screen:
            self.assertIsNone(screen)
        options.run=True; robot=Robot()
        expected={'panel':'st7789_240x320','sck':4,'mosi':5,'cs':15,'dc':7,'rst':6,
                  'backlight':-1,'rotation':1,'invert':True}
        # The learner may change their port/rotation; use an explicit fixture.
        with patch.object(self.common.settings,'DISPLAY',expected), self.common.screen_session(
                options,robot_factory=lambda **kw:robot) as screen:
            screen.show('点赞',.9)
        self.assertTrue(robot.closed)
        self.assertEqual(robot.display.calls[0],('set',expected))
        self.assertNotIn('configure',[call[0] for call in robot.display.calls])

    def test_stable_unknown_multiple_low_score_and_old_frames_do_not_replay(self):
        gesture=load('gesture_screen')
        def result(label='Thumb_Up',score=.9,hands=1):
            return SimpleNamespace(hand_landmarks=[[SimpleNamespace(x=.5,y=.5)]*21 for _ in range(hands)],
                                   gestures=[[SimpleNamespace(category_name=label,score=score)] for _ in range(hands)])
        accepted=gesture.gesture_result(result())
        self.assertEqual(accepted['display'],'点赞')
        for invalid in (result('None'),result(score=.1),result(hands=0),result(hands=2)):
            self.assertIsNone(gesture.gesture_result(invalid)['label'])
        gate=self.common.StableGate()
        self.assertIsNone(gate.observe('Thumb_Up',1,now=1))
        self.assertIsNone(gate.observe('Thumb_Up',1.1,now=1.1))
        self.assertEqual(gate.observe('Thumb_Up',1.2,now=1.2),'Thumb_Up')
        for stamp in (0,100):
            self.assertIsNone(gate.observe('Thumb_Up',stamp,now=2))
            self.assertEqual(gate.count,0)
        gate.observe('Thumb_Up',2,now=2)
        self.assertIsNone(gate.observe(None,2.1,now=2.1))
        self.assertEqual(gate.count,0)

    def test_display_text_and_image_stay_within_limits_and_report_unverified(self):
        from PIL import Image
        robot=Robot()
        output=self.common.ScreenOutput(robot,'text')
        report=output.show('类别'+('long category '*30),.75)
        self.assertFalse(report['physical_verified'])
        self.assertTrue(all(len(item[1].encode('utf-8'))<=192 for item in robot.display.calls if item[0]=='text'))
        source=Image.new('RGB',(50,80),'blue'); before=source.tobytes()
        output=self.common.ScreenOutput(robot,'image')
        output.show('photo',.8,image=source)
        self.assertIn(('image',(320,240)),robot.display.calls)
        self.assertEqual(source.tobytes(),before)
        output.show('手势图',.8,points=[(.5,.5)]*21)
        with self.assertRaises(ValueError): output.show('x',float('nan'))
        source.close()

    def test_missing_display_capability_and_failure_close_session(self):
        robot=Robot(); robot.get_info=lambda:{'capabilities':{'display':True}}
        with self.assertRaises(ValueError), self.common.screen_session(
                SimpleNamespace(run=True,port='COM5',mode='text'),robot_factory=lambda **kw:robot):
            self.fail('must refuse old persistent wiring fallback')
        self.assertTrue(robot.closed)
        self.assertEqual(robot.display.calls,[])

    def test_no_run_only_checks_and_never_constructs_camera_or_model(self):
        gesture=load('gesture_screen')
        with patch.object(gesture,'check_readiness',return_value={'available':True}), \
                patch.object(gesture,'GestureBackend',side_effect=AssertionError('not preview/run')), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(gesture.main(['--check']),0)
            self.assertEqual(gesture.main([]),0)
            self.assertEqual(gesture.main(['--check','--port','COM17']),0)
            self.assertIn('COM17',output.getvalue())


if __name__=='__main__': unittest.main()
