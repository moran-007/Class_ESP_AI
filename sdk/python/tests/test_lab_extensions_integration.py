"""Exchange actual lab exports and execute derived plans on production C++ only."""
from importlib.util import find_spec
import os
from pathlib import Path
import tempfile
import unittest

from ai_robot import ActionExecutor, HardwareBindings, Robot
from test_native_integration import ProcessTransport


@unittest.skipUnless(all(find_spec(x) for x in ('numpy', 'PIL', 'cv2')), 'optional classroom dependencies')
class LabExchangeTests(unittest.TestCase):
    def test_actual_vision_and_multimodal_exports_import_as_static_evidence(self):
        from ai_robot.learning import vision
        from ai_robot import multimodal, hardware_learning
        frame = vision.demo_frame()
        detector, settings = vision.ColorDetector(), vision.Settings()
        report = vision.report(frame, detector.detect(frame, settings), 'synthetic-demo',
                               detector.name, settings, 0, 'exchange-1')
        visual, _ = multimodal.visual_result(frame, detector, settings, 'synthetic-demo')
        fused = multimodal.evidence(visual=visual, image_source='synthetic-demo')
        with tempfile.TemporaryDirectory() as folder:
            evidence = []
            for index, payload in enumerate((report, fused)):
                path = Path(folder) / f'export-{index}.json'
                vision.save_report(path, payload)
                value = hardware_learning.import_evidence(path)
                self.assertTrue(value['static'])
                self.assertIsNone(value['captured_at'])
                self.assertFalse(value['physical_verified'])
                self.assertEqual(len(value['suggestions']), 5)
                self.assertTrue(all(item['accepted'] for item in value['suggestions']))
                evidence.append(value)
        self.assertEqual([s['plan'] for s in evidence[0]['suggestions']],
                         [s['plan'] for s in evidence[1]['suggestions']])

    def test_actual_image_training_report_is_compatible_with_evaluation(self):
        from ai_robot.learning import image
        from ai_robot import evaluation
        with tempfile.TemporaryDirectory() as folder:
            dataset = image.Dataset(Path(folder) / 'dataset')
            dataset.demo(n=12)
            _, _, report = image.train(dataset.root, dataset.rows, epochs=3)
            path = Path(folder) / 'report.json'
            image.write_json(path, report)
            imported = evaluation.import_image(path)
            self.assertEqual(imported['total'], report['split_counts'][2])
            self.assertAlmostEqual(imported['accuracy'], report['accuracy'])

    @unittest.skipUnless(os.environ.get('AI_MAKER_NATIVE'), 'needs production native core')
    def test_static_suggestion_executes_on_existing_core_without_promoting_verification(self):
        from ai_robot.learning import vision
        from ai_robot import hardware_learning
        with tempfile.TemporaryDirectory() as folder:
            frame, detector, settings = vision.demo_frame(), vision.ColorDetector(), vision.Settings()
            path = Path(folder) / 'vision.json'
            vision.save_report(path, vision.report(frame, detector.detect(frame, settings),
                               'synthetic-demo', detector.name, settings, 0, 'native-1'))
            suggestion = hardware_learning.import_evidence(path)['suggestions'][0]
            wire = ProcessTransport(os.environ['AI_MAKER_NATIVE'], str(Path(folder) / 'device.json'))
            try:
                with Robot(transport=wire, heartbeat_interval=None, timeout=5) as robot:
                    robot.start()
                    executor = ActionExecutor(robot, bindings=HardwareBindings(brightness=8), allowed_tools=('light',))
                    ticket = executor.prepare(suggestion['plan'])
                    self.assertEqual(robot.get_status()['led']['blue'], 0)
                    result = executor.execute(ticket, confirmed=True)
                    self.assertTrue(result.ok)
                    self.assertFalse(result.to_dict()['physical_verified'])
                    self.assertEqual(robot.get_status()['led'][suggestion['plan']['actions'][0]['color']], 8)
                    with self.assertRaises(ValueError):
                        executor.execute(ticket, confirmed=True)
            finally:
                wire.close()


if __name__ == '__main__':
    unittest.main()
