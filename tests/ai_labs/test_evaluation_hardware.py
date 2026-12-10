"""New desktop labs retain explicit evidence selection and separate observations."""
import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class EvaluationHardwareGuiTests(unittest.TestCase):
    def test_local_gui_flows_and_context_invalidation_without_devices(self):
        try:
            import tkinter as tk
            probe = tk.Tk()
            probe.withdraw()
            probe.destroy()
        except (ImportError, RuntimeError) as failure:
            self.skipTest('Tk unavailable: ' + str(failure))
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'AI_MAKER_LAB_WORKSPACE': folder}):
            for name in ('evaluation', 'hardware_lab'):
                with self.subTest(lab=name):
                    module = importlib.import_module('ai_maker_labs.' + name)
                    root = tk.Tk()
                    root.withdraw()
                    try:
                        app = module.App(root)
                        from ai_maker_labs.integrations import install
                        install(app, 'hardware' if name == 'hardware_lab' else name)
                        root.update_idletasks()
                        if name == 'evaluation':
                            app.knn()
                            self.assertEqual(app.report['total'], 36)
                            app.reject_demo()
                            self.assertIn('rejection', app.report)
                            from ai_robot.learning import knn
                            from ai_robot.evaluation_adapters import evaluate_saved
                            saved, data = Path(folder) / 'adc.json', Path(folder) / 'adc.csv'
                            model = knn.KNN().fit(knn.demo_rows())
                            model.save(saved)
                            knn.save_csv(data, [model.rows[0], (2048, 'medium'), (4095, 'high')])
                            report, records = evaluate_saved(saved, data, 'knn')
                            app.set_data(report, records)
                            app.th.set('.8')
                            app.apply_threshold()
                            self.assertEqual(app.report['provenance'], report['provenance'])
                            self.assertEqual(app.report['overlap_excluded'], report['overlap_excluded'])
                        else:
                            app.demo()
                            app.train()
                            app.predict_adc()
                            before = app.hardware_context()
                            self.assertEqual(app.hardware_plan()['actions'][0]['action'], 'light')
                            app.set_adc(100)
                            self.assertNotEqual(before, app.hardware_context())
                            with self.assertRaises(ValueError):
                                app.hardware_plan()
                            evidence = Path(folder) / 'report.json'
                            evidence.write_text(json.dumps({'schema_version': 1, 'source': '模拟',
                                'engine': 'HSV规则（非AI）', 'size': [100, 100], 'detections': [
                                    {'label': 'red', 'box_xyxy': [0, 0, 20, 20], 'score': None}]}), encoding='utf-8')
                            app.load_evidence_path(evidence)
                            with self.assertRaises(ValueError):
                                app.hardware_plan()
                            app.select_evidence(0)
                            self.assertEqual(app.hardware_plan()['actions'][0]['color'], 'blue')
                            app.simulate()
                            self.assertFalse(app.records[-1]['physical_verified'])
                            app.record_observation('看见蓝灯', confirmed=True)
                            self.assertEqual(app.records[-1]['kind'], 'manual_observation')
                            self.assertFalse(app.records[-1]['physical_verified'])
                            app.action_kind.set('tone')
                            app.preview_manual()
                            with self.assertRaises(ValueError):
                                app.hardware_plan()
                            app.simulate()
                            self.assertEqual(app.virtual_state['tone'], 440)
                        controls = [child for bar in root.winfo_children() for child in bar.winfo_children()
                                    if child.winfo_class() == 'TButton'
                                    and child.cget('text') == '软硬件协同设置／真实操作']
                        self.assertEqual(len(controls), 1)
                        controls[0].invoke()
                        self.assertFalse(app.hardware_panel.link.connected)
                        if name == 'hardware_lab':
                            self.assertEqual(app.hardware_panel.plan_provider, app.hardware_plan)
                            self.assertEqual(app.hardware_panel.adc_receiver, app.set_adc)
                            self.assertEqual(app.hardware_panel.audio_receiver, app.receive_audio_clip)
                        app.hardware_panel.close()
                    finally:
                        for ticket in root.tk.call('after', 'info'):
                            root.after_cancel(ticket)
                        root.destroy()


if __name__ == '__main__':
    unittest.main()
