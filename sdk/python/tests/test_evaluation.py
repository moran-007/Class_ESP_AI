"""Classification evaluation and saved models share the existing SDK semantics."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ai_robot import evaluation
from ai_robot.evaluation_adapters import evaluate_saved
from ai_robot.learning import knn


class EvaluationTests(unittest.TestCase):
    def test_class_imbalance_and_undefined_metrics(self):
        report = evaluation.evaluate_records(evaluation.imbalance_demo())
        self.assertEqual(report['accuracy'], .95)
        self.assertEqual(report['balanced_accuracy'], .5)
        report = evaluation.matrix_metrics(['A', 'B'], [[1, 0], [0, 0]])
        self.assertIsNone(report['per_class'][1]['precision'])
        self.assertIsNone(report['per_class'][1]['recall'])
        self.assertIsNone(report['per_class'][1]['f1'])
        self.assertEqual(report['macro_f1'], 1)

    def test_rejection_keeps_original_matrix_and_undefined_denominators(self):
        records = [{'id': '1', 'actual': 'A', 'predicted': 'B', 'score': .2, 'margin': .1},
                   {'id': '2', 'actual': 'B', 'predicted': 'B', 'score': .3, 'margin': .2}]
        original = evaluation.evaluate_records(records)
        report = evaluation.evaluate_records(records, threshold=.8, background='B')
        self.assertEqual(report['confusion'], original['confusion'])
        self.assertEqual(report['accuracy'], original['accuracy'])
        self.assertIsNone(report['rejection']['accepted_accuracy'])
        self.assertEqual(report['records'][0]['decision'], evaluation.REJECT)

    def test_bad_records_fail_with_value_error(self):
        valid = [{'id': '1', 'actual': 'A', 'predicted': 'B'}]
        for rows in ([], [None], [{}], valid * 2,
                     [{'id': '1', 'actual': ['A'], 'predicted': 'B'}],
                     [{'id': '1', 'actual': 'A', 'predicted': 'B', 'score': True}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                evaluation.evaluate_records(rows)
        for threshold in (True, '0', float('nan'), -1, 10 ** 1000):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                evaluation.evaluate_records(valid, threshold=threshold)
        with self.assertRaises(ValueError):
            evaluation.evaluate_records(valid, threshold=.2)
        with self.assertRaises(ValueError):
            evaluation.matrix_metrics(['A', 'B'], [[True, 0], [0, 0]])

    def test_csv_limits_duplicate_headers_and_json_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'input.csv'
            path.write_text('id,actual,predicted\n1,A,B\n2,B,B\n', encoding='utf-8')
            self.assertEqual(len(evaluation.import_predictions(path)), 2)
            with patch.object(evaluation, 'MAX_ROWS', 1), self.assertRaises(ValueError):
                evaluation.read_csv(path)
            with patch.object(evaluation, 'MAX_FILE_BYTES', 5), self.assertRaises(ValueError):
                evaluation.read_csv(path)
            for content in ('id,id\n1,2\n', 'id,actual,predicted\n1,A\n', 'other\n1\n'):
                path.write_text(content, encoding='utf-8')
                with self.subTest(content=content), self.assertRaises(ValueError):
                    evaluation.import_predictions(path)
            path.write_text('{"schema":1,"schema":1}', encoding='utf-8')
            with self.assertRaises(ValueError):
                evaluation.read_json(path)

    def test_historical_image_report_does_not_invent_records(self):
        data = {'schema': 1, 'mode': 'lite', 'labels': ['A', 'B'],
                'confusion': [[2, 1], [0, 2]], 'history': [], 'errors': [
                    {'id': 'a', 'actual': 'A', 'predicted': 'B'}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'image.json'
            path.write_text(json.dumps(data), encoding='utf-8')
            report = evaluation.import_image(path)
            self.assertEqual(report['accuracy'], .8)
            self.assertNotIn('records', report)
            self.assertFalse(report['physical_verified'])
            for field, value in [('rejection', []), ('errors', [
                    {'id': 'a', 'actual': 'A', 'predicted': 'B', 'score': True}])]:
                bad = dict(data, **{field: value})
                path.write_text(json.dumps(bad), encoding='utf-8')
                with self.subTest(field=field), self.assertRaises(ValueError):
                    evaluation.import_image(path)
            data['schema'] = True
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaises(ValueError):
                evaluation.import_image(path)

    def test_current_image_training_report_roundtrip(self):
        try:
            from ai_robot.learning import image
        except ImportError:
            self.skipTest('optional image dependencies are not installed')
        with tempfile.TemporaryDirectory() as folder:
            dataset = image.Dataset(folder)
            dataset.demo(n=5)
            _, _, original = image.train(dataset.root, dataset.rows, epochs=1)
            path = Path(folder) / 'image.json'
            path.write_text(json.dumps(original), encoding='utf-8')
            report = evaluation.import_image(path)
            self.assertEqual(report['split_counts'], original['split_counts'])
            self.assertEqual(report['confusion'], original['confusion'])
            self.assertEqual(report['history'], original['history'])
            self.assertNotIn('records', report)

    def test_adc_adapter_preserves_prediction_and_excludes_training_overlap(self):
        with tempfile.TemporaryDirectory() as folder:
            model = knn.KNN().fit(knn.demo_rows())
            path, data = Path(folder) / 'model.json', Path(folder) / 'test.csv'
            model.save(path)
            knn.save_csv(data, [model.rows[0], (2048, 'medium'), (4095, 'high')])
            report, records = evaluate_saved(path, data, 'knn')
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]['predicted'], model.predict(2048)[0])
            self.assertEqual(report['overlap_excluded'], 1)
            with patch('ai_robot.evaluation_adapters.MAX_COMPARISONS', 1), self.assertRaises(ValueError):
                evaluate_saved(path, data, 'knn')

    def test_knn_demo_chooses_validation_k_and_tests_only_selected_model(self):
        records, curve, best = evaluation.knn_demo()
        self.assertEqual(len(records), 36)
        self.assertEqual(best, max(curve, key=lambda row: row['val_accuracy'])['k'])
        self.assertEqual(set(records[0]), {'id', 'actual', 'predicted', 'score', 'margin'})
        self.assertTrue(all(0 <= row['score'] <= 1 for row in records))

    def test_base_evaluation_does_not_import_optional_devices(self):
        code = ("from ai_robot import evaluation, evaluation_adapters, hardware_learning; "
                "import sys; assert not {'numpy','tkinter','sounddevice','cv2'} & set(sys.modules)")
        subprocess.run([sys.executable, '-c', code], env=os.environ.copy(),
                       check=True, capture_output=True, text=True)


class SoundAdapterTests(unittest.TestCase):
    def test_existing_source_less_sound_model_and_explicit_provenance(self):
        try:
            from ai_robot.learning import sound
        except ImportError:
            self.skipTest('optional numpy is not installed')
        X = [[float(i)] * len(sound.FEATURES) for i in (0, 1, 4, 5, 8, 9)]
        labels = ['clap', 'clap', 'knock', 'knock', 'noise', 'noise']
        model = sound.KNN(X, labels, 2)
        with tempfile.TemporaryDirectory() as folder:
            path, csv_path = Path(folder) / 'sound.json', Path(folder) / 'sound.csv'
            model.save(path)
            with csv_path.open('w', encoding='utf-8', newline='') as output:
                writer = csv.DictWriter(output, fieldnames=['id', 'label', 'source', *sound.FEATURES])
                writer.writeheader()
                writer.writerow(dict(id='new', label='clap', source='模拟/新批次',
                                     **{name: .25 for name in sound.FEATURES}))
            report, records = evaluate_saved(path, csv_path, 'sound')
            self.assertEqual(records[0]['predicted'], model.predict([.25] * 11)[0])
            self.assertEqual(report['provenance']['model_source'], '未声明')
            self.assertFalse(report['provenance']['verified'])
            declared, _ = evaluate_saved(path, csv_path, 'sound', sound_source='模拟')
            self.assertEqual(declared['provenance']['model_source'], '模拟')
            self.assertNotIn('source', json.loads(path.read_text(encoding='utf-8')))
            with self.assertRaises(ValueError):
                evaluate_saved(path, csv_path, 'sound', sound_source='真实/WAV')
            content = csv_path.read_text(encoding='utf-8').replace('模拟/新批次', '来源不明')
            csv_path.write_text(content, encoding='utf-8')
            unknown, _ = evaluate_saved(path, csv_path, 'sound')
            self.assertEqual(unknown['provenance']['test_source'], '未声明')


if __name__ == '__main__':
    unittest.main()
