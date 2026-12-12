"""Explicit window delegation stays opt-in and closes with the Vision owner."""
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

from ai_robot import Vision


class PreviewApiTests(unittest.TestCase):
    def test_preview_is_explicit_reused_and_closed_without_revival(self):
        events=[]
        class Window:
            def __init__(self,title): self.closed=False; events.append(('open',title))
            def show(self,result): events.append(('show',result)); return not self.closed
            def wait(self,seconds): events.append(('wait',seconds)); return not self.closed
            def close(self): self.closed=True; events.append(('close',))
        module=ModuleType('ai_robot.vision_preview');module.RecognitionPreview=Window
        with patch.dict(sys.modules,{'ai_robot.vision_preview':module}):
            ai=Vision()
            self.assertEqual(events,[])
            with self.assertRaises(RuntimeError): ai.preview_wait(.1)
            self.assertTrue(ai.preview({'label':'Thumb_Up'},title='手势'))
            self.assertTrue(ai.preview_wait(.2))
            ai._preview.close()
            self.assertFalse(ai.preview({'label':None}))
            self.assertFalse(ai.preview_wait(0))
            self.assertEqual(sum(e[0]=='open' for e in events),1)
            ai.close(); before=list(events); ai.close()
            self.assertEqual(events,before)
            with self.assertRaises(RuntimeError): ai.preview({})


if __name__=='__main__': unittest.main()
