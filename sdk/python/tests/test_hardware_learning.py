"""Evidence only produces reviewable plans; it cannot send device commands."""
import json
from pathlib import Path
import tempfile
import unittest

from ai_robot import hardware_learning as h
from ai_robot.agent import parse
from ai_robot.learning import knn


class HardwareLearningTests(unittest.TestCase):
    def evidence_file(self, data):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'report.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def visual(self):
        return {'schema_version': 1, 'source': '合成演示图片', 'engine': 'HSV规则（非AI）',
                'size': [640, 480], 'detections': [{'label': 'red', 'score': None,
                'box_xyxy': [0, 0, 100, 100], 'center_normalized': [1, 1], 'zone': 'right'}]}

    def test_adc_suggestion_accept_and_reject_use_sdk_model(self):
        model = knn.KNN().fit([(100, 'low'), (101, 'low'), (102, 'low'),
                               (2000, 'medium'), (2001, 'medium'), (2002, 'medium'),
                               (4000, 'high'), (4001, 'high'), (4002, 'high')])
        accepted = h.adc_action(model, 101)
        self.assertTrue(accepted['accepted'])
        self.assertEqual(accepted['action'], {'action': 'light', 'color': 'blue'})
        self.assertFalse(accepted['physical_verified'])
        parse(json.dumps(accepted['plan']))
        rejected = h.adc_action(model, 900)
        self.assertFalse(rejected['accepted'])
        self.assertIsNone(rejected['plan'])

    def test_import_recomputes_center_without_refreshing_capture_time(self):
        report = h.import_evidence(self.evidence_file(self.visual()))
        self.assertTrue(report['static'])
        self.assertIsNone(report['captured_at'])
        self.assertEqual(report['source'], 'imported_unverified')
        item = report['suggestions'][0]
        self.assertEqual(item['zone'], 'left')
        self.assertEqual(item['action'], {'action': 'light', 'color': 'blue'})
        self.assertAlmostEqual(item['center_normalized'][0], 50 / 640)
        self.assertIsNone(item['captured_at'])
        self.assertFalse(item['physical_verified'])
        self.assertEqual(item['declared_source'], '合成演示图片')
        parse(json.dumps(item['plan']))

    def test_current_vision_report_roundtrip_keeps_static_geometry(self):
        try:
            from ai_robot.learning import vision
            import cv2
        except ImportError:
            self.skipTest('optional vision dependencies are not installed')
        frame, settings, detector = vision.demo_frame(), vision.Settings(), vision.ColorDetector()
        detections = detector.detect(frame, settings)
        report = vision.report(frame, detections, 'synthetic-demo', detector.name, settings, 0, 'demo-1')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'vision.json'
            vision.save_report(path, report)
            imported = h.import_evidence(path)
        self.assertEqual(len(imported['suggestions']), len(detections))
        for item, detection in zip(imported['suggestions'], detections):
            self.assertEqual(item['size'], report['image_size'])
            self.assertEqual(item['center_normalized'], detection.as_dict(640, 480)['center_normalized'])
            self.assertTrue(item['accepted'])
            self.assertIsNone(item['captured_at'])

    def test_import_rejects_box_outside_frame_and_bool_schema(self):
        for schema, box in [(True, [0, 0, 20, 20]), (1, [0, 0, 1000, 100]),
                            (1, [10, 0, 10, 100]), (1, [False, 0, 20, 20])]:
            value = self.visual()
            value['schema_version'] = schema
            value['detections'][0]['box_xyxy'] = box
            with self.subTest(schema=schema, box=box), self.assertRaises(ValueError):
                h.import_evidence(self.evidence_file(value))

    def test_untrusted_commands_are_ignored_and_provenance_preserved(self):
        visual = self.visual()
        visual['source'] = '来自文件，不是实时摄像头'
        visual['captured_at'] = '2020-01-01T00:00:00Z'
        visual['actions'] = [{'action': 'servo', 'angle': 150}]
        value = {'schema_version': 1, 'visual': visual, 'image_source': '模拟/外部',
                 'actions': [{'action': 'tone', 'frequency': 1000}], 'physical_verified': True}
        report = h.import_evidence(self.evidence_file(value))
        self.assertEqual(report['suggestions'][0]['declared_captured_at'], visual['captured_at'])
        self.assertIsNone(report['captured_at'])
        self.assertEqual(report['suggestions'][0]['action']['action'], 'light')
        self.assertFalse(report['physical_verified'])

    def test_sound_evidence_requires_vote_and_distance_and_text_is_bounded(self):
        value = {'schema_version': 1, 'visual': None, 'sound_classification': {
            'label': '拍手声', 'vote_ratio': 1, 'source': '合成演示'}}
        report = h.import_evidence(self.evidence_file(value))
        self.assertIsNone(report['suggestions'][0]['plan'])
        value['sound_classification']['nearest_distance'] = .2
        value['image_classification'] = {'label': '好' * 41, 'score': .99, 'accepted': True}
        report = h.import_evidence(self.evidence_file(value))
        self.assertTrue(report['suggestions'][0]['accepted'])
        self.assertFalse(report['suggestions'][1]['accepted'])
        self.assertIsNone(report['suggestions'][1]['plan'])

    def test_zero_declared_timestamp_is_preserved_without_becoming_live(self):
        value = {'schema_version': 1, 'visual': None, 'captured_at': 'outer-time',
                 'sound_classification': {'label': 'clap', 'vote_ratio': 1,
                                          'nearest_distance': 0, 'captured_at': 0}}
        report = h.import_evidence(self.evidence_file(value))
        self.assertEqual(report['suggestions'][0]['declared_captured_at'], 0)
        self.assertIsNone(report['suggestions'][0]['captured_at'])

    def test_train_and_load_adc_share_model_format(self):
        model, report = h.train_adc(knn.demo_rows())
        self.assertEqual(report['train_count'] + report['total'], 60)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'model.json'
            model.save(path)
            self.assertEqual(h.load_adc(path).predict(2048), model.predict(2048))

    def test_sound_clip_uses_sdk_pcm_scale_and_rejects_silence(self):
        try:
            import numpy as np
            from ai_robot.learning import sound
        except ImportError:
            self.skipTest('optional numpy is not installed')
        from ai_robot.audio import AudioClip
        rng = np.random.default_rng(11)
        audio = sound.synth('clap', rng)
        clip = AudioClip((audio * 32767).astype('<i2').tobytes())
        features = sound.extract(sound.from_audio_clip(clip))
        model = sound.KNN([features, sound.extract(sound.synth('knock', rng)),
                           sound.extract(sound.synth('noise', rng))], list(sound.LABELS), 1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sound.json'
            model.save(path)
            result = h.sound_predict(clip, path, source='真实ESP32麦克风')
            self.assertEqual(result['label'], model.predict(features)[0])
            self.assertEqual(result['distance'], 0)
            self.assertFalse(result['physical_verified'])
            silent = h.sound_predict(AudioClip(b'\0' * 64000), path)
            self.assertFalse(silent['accepted'])
            self.assertIsNone(silent['plan'])


if __name__ == '__main__':
    unittest.main()
