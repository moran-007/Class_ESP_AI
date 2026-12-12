"""Real Tk widget smoke checks; never connect a serial port, record or call a gateway."""

import importlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class GuiSmokeTests(unittest.TestCase):
    def test_six_interfaces_keep_local_teaching_flows_and_start_without_hardware(self):
        try:
            import tkinter as tk
        except ImportError as failure:
            self.skipTest('Tk unavailable: ' + str(failure))
        try:
            probe = tk.Tk()
            probe.withdraw()
            probe.destroy()
        except tk.TclError as failure:
            self.skipTest('Tk display unavailable: ' + str(failure))
        from ai_maker_labs.integrations import install
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'AI_MAKER_LAB_WORKSPACE':folder}):
            for name in ('knn','sound','text','knowledge','robot','agent'):
                if name == 'sound' and importlib.util.find_spec('numpy') is None:
                    continue
                with self.subTest(lab=name):
                    root = tk.Tk()
                    root.withdraw()
                    app = None
                    try:
                        module = importlib.import_module('ai_maker_labs.' + name)
                        app = getattr(module,'App',getattr(module,'Lab',None))(root)
                        install(app,name)
                        root.update_idletasks()
                        self.assertFalse(app.cloud_enabled.get())
                        self.assertIsNone(app.hardware_panel)
                        if name == 'knn':
                            app.demo();app.train();app.set_adc(350)
                            self.assertIsNotNone(app.model)
                        elif name == 'sound':
                            app.demo();app.train()
                            self.assertIsNotNone(app.model)
                        elif name == 'text':
                            app.local();app.demo_prompt();app.evaluate()
                            self.assertIn('固定离线示例',app.answers['A'].get('1.0','end'))
                        elif name == 'knowledge':
                            app.preview()
                            self.assertIsNotNone(app.prepared)
                        elif name == 'robot':
                            app.local()
                            self.assertIsNotNone(app.pending)
                        else:
                            app.make_preview();app.generate();app.validate()
                            self.assertIsNotNone(app.approved)
                        controls = [child for bar in root.winfo_children() for child in bar.winfo_children()
                                    if child.winfo_class() == 'TButton' and child.cget('text') == '软硬件协同设置／真实操作']
                        self.assertEqual(len(controls),1)
                        controls[0].invoke()
                        self.assertIsNotNone(app.hardware_panel)
                        self.assertFalse(app.hardware_panel.link.connected)
                        app.hardware_panel.close()
                    finally:
                        if app is not None and hasattr(app,'cancel'):
                            app.cancel.set()
                        for ticket in root.tk.call('after','info'):
                            root.after_cancel(ticket)
                        root.destroy()


if __name__ == '__main__':
    unittest.main()
