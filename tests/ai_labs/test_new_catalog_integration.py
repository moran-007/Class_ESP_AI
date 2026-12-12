"""Every new entry reaches the shared panel without opening USB or a network."""
import importlib
import os
import tempfile
import unittest
from unittest.mock import patch


class CatalogIntegrationTests(unittest.TestCase):
    def test_new_entries_share_launcher_workspace_teacher_and_hardware_controls(self):
        import tkinter as tk
        try:
            probe = tk.Tk(); probe.withdraw(); probe.destroy()
        except tk.TclError as error:
            self.skipTest(str(error))
        from ai_maker_labs.__main__ import check, GUI_MODULES
        from ai_maker_labs.integrations import install
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'AI_MAKER_LAB_WORKSPACE': folder}), \
                patch('serial.Serial', side_effect=AssertionError('must not open USB')):
            for key in ('image', 'evaluation', 'vision', 'gesture', 'multimodal', 'hardware'):
                with self.subTest(lab=key):
                    self.assertTrue(check(key)['available'], check(key))
                    root = tk.Tk(); root.withdraw(); app = None
                    try:
                        app = importlib.import_module('ai_maker_labs.' + GUI_MODULES.get(key, key)).App(root)
                        install(app, key)
                        root.update_idletasks()
                        self.assertFalse(app.cloud_enabled.get())
                        controls = [child for bar in root.winfo_children() for child in bar.winfo_children()
                                    if child.winfo_class() == 'TButton' and child.cget('text') == '软硬件协同设置／真实操作']
                        self.assertEqual(len(controls), 1)
                        controls[0].invoke()
                        self.assertFalse(app.hardware_panel.link.connected)
                        if callable(getattr(app, 'hardware_plan', None)):
                            self.assertEqual(app.hardware_panel.plan_provider, app.hardware_plan)
                    finally:
                        if app is not None:
                            if app.hardware_panel is not None: app.hardware_panel.close()
                            closer = getattr(app, 'close', None)
                            if closer is not None: closer()
                            else: root.destroy()
                        else: root.destroy()


if __name__ == '__main__':
    unittest.main()
