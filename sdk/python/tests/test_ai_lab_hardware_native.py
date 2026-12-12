"""AI kernels and portable examples against production C++ with simulated pins."""
from contextlib import redirect_stdout
from importlib.util import find_spec
import io
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest

from ai_robot import Robot, ActionExecutor, HardwareBindings
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE'),'needs production native core')
class AiLabNativeTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.index=0

    def connect(self, **ignored):
        self.index+=1
        state=Path(self.folder.name)/f'device-{self.index}.json'
        wire=ProcessTransport(os.environ['AI_MAKER_NATIVE'],str(state))
        self.addCleanup(wire.close)
        robot=Robot(transport=wire,heartbeat_interval=None,timeout=5)
        self.addCleanup(robot.close)
        return robot

    def example(self,name,**extra):
        path=Path(__file__).resolve().parents[3]/'examples'/'portable'/'ai_labs'/name
        module=runpy.run_path(str(path))
        options=SimpleNamespace(run=True,port='unused-native',model=None,samples=2,pin=1,
            text='请把灯打开',question='台灯旋钮有什么作用？',
            task='打开蓝灯，然后回到中间')
        options.__dict__.update(extra)
        with redirect_stdout(io.StringIO()):
            return module['run'](options,robot_factory=self.connect)

    def test_adc_text_knowledge_robot_agent_examples_use_production_core(self):
        for name,extra in [
            ('32_knn_hardware.py',{}),('34_text_hardware.py',{}),
            ('35_knowledge_hardware.py',{}),('36_robot_hardware.py',{}),
            ('37_agent_hardware.py',{'task':'读取传感器，然后打开绿灯，然后显示文字：完成'})]:
            with self.subTest(name=name):
                result=self.example(name,**extra)
                entries=result if isinstance(result,list) else [result]
                for item in entries:
                    self.assertTrue(item['execution']['ok'],item)
                    self.assertIs(item['execution']['physical_verified'],False)

    @unittest.skipUnless(find_spec('numpy'),'needs optional sound dependency')
    def test_board_audio_to_sound_model_to_rgb(self):
        result=self.example('33_sound_hardware.py')
        self.assertTrue(result['execution']['ok'])
        self.assertEqual(result['prediction']['source'],'esp32_microphone')
        self.assertEqual(result['prediction']['score_kind'],'vote_fraction')

    def test_four_real_tools_and_invalid_last_action(self):
        with self.connect() as robot:
            robot.servo.set(17,name='arm',min_angle=40,max_angle=120)
            robot.display.set(panel='st7789_240x320',SCL=10,SDA=11,CS=14,
                DC=21,RES=7,BLK=6,rotation=1)
            robot.start(); robot.analog.set(1)
            executor=ActionExecutor(robot,bindings=HardwareBindings(
                servo_name='arm',servo_min_angle=40,servo_max_angle=120,
                adc_pin=1,screen=True))
            with self.assertRaises(ValueError):
                executor.prepare({'actions':[{'action':'light','color':'red'},
                    {'action':'servo','angle':130}]})
            self.assertEqual(robot.get_status()['led']['red'],0)
            ticket=executor.prepare({'reply':'test','actions':[
                {'action':'read_sensor'},{'action':'light','color':'green'},
                {'action':'servo','angle':90},{'action':'show_text','text':'完成'}]})
            report=executor.execute(ticket,confirmed=True)
            self.assertTrue(report.ok)
            state=robot.get_status()
            self.assertEqual(state['led']['green'],16)
            self.assertEqual(state['servos'][0]['angle'],90)
            self.assertEqual([s['status'] for s in report.steps],['acknowledged']*4)
            self.assertFalse(report.to_dict()['physical_verified'])


if __name__=='__main__': unittest.main()
