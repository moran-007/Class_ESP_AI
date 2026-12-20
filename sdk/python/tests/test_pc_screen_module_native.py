"""The module's text and bitmap use production C++ display, not a real screen."""
import importlib.util
import os
from pathlib import Path
from runpy import run_path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ai_robot import Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE') and importlib.util.find_spec('PIL'),
                     'needs native core and optional Pillow')
class PcModuleNativeTests(unittest.TestCase):
    def test_seven_pin_screen_text_gesture_graph_and_classified_image(self):
        from PIL import Image
        folder=Path(__file__).resolve().parents[3]/'tests/modules/pc_vision_screen'
        spec=importlib.util.spec_from_file_location('pc_native_common',folder/'common.py')
        common=importlib.util.module_from_spec(spec)
        preset = run_path(str(folder / 'hardware_defaults_example.py'))
        settings = SimpleNamespace(PORT='native', CAMERA=0, DISPLAY=preset['DISPLAY'])
        with patch.object(sys, 'path', [str(folder), *sys.path]), \
                patch.dict(sys.modules, {'hardware_defaults': settings}):
            spec.loader.exec_module(common)
        with tempfile.TemporaryDirectory() as directory:
            wire=ProcessTransport(os.environ['AI_MAKER_NATIVE'],str(Path(directory)/'state.json'))
            try:
                robot=Robot(transport=wire,heartbeat_interval=None,timeout=5)
                with common.screen_session(SimpleNamespace(run=True,port='native',mode='image'),
                                           robot_factory=lambda **kw:robot) as screen:
                    self.assertEqual(screen.size,(320,240))
                    screen.mode='text'; self.assertFalse(screen.show('点赞',.9)['physical_verified'])
                    screen.mode='image'; self.assertFalse(screen.show('握拳',.9,points=[(.5,.5)]*21)['physical_verified'])
                    with Image.new('RGB',(120,80),'blue') as image:
                        self.assertEqual(screen.show('blue image',.75,image=image)['state'],'commanded')
                    state=robot.get_status()['display']
                    self.assertTrue(state['active'])
                    self.assertEqual(state['panel'],'st7789_240x320')
                    self.assertFalse(state.get('physical_verified',False))
            finally:
                wire.close()


if __name__=='__main__': unittest.main()
