"""Real lightweight training, compatible NPZ, and untrusted model boundaries."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
from PIL import Image
from ai_robot.learning import image


class ImageLearningTests(unittest.TestCase):
    def test_public_maximum_labels_with_unicode_and_escapes_roundtrip(self):
        labels = [f'{i:03d}' + '物'*35 + '"\\' for i in range(100)]
        self.assertTrue(all(len(label) == 40 for label in labels))
        model = image.Model('lite', labels, np.zeros(76), np.ones(76),
                            np.zeros((76,64)), np.zeros(64), np.zeros((64,100)), np.zeros(100))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'maximum-labels.npz'
            model.save(path)
            loaded = image.Model.load(path)
            self.assertEqual(loaded.labels, labels)
            np.testing.assert_allclose(loaded.forward(np.zeros(76)), model.forward(np.zeros(76)))

    def test_real_training_group_split_and_npz_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            data = image.Dataset(directory)
            self.assertEqual(data.demo(n=5), 15)
            labels, parts = image.split_rows(data.rows)
            self.assertEqual(len(labels), 3)
            self.assertEqual(sorted(i for part in parts for i in part), list(range(15)))
            model, extractor, report = image.train(data.root, data.rows, epochs=3, roi=75,
                                                   methods=('light',), copies=1)
            self.assertEqual(report['split_counts'], [9, 3, 3])
            self.assertEqual(report['training_augmented_count'], 18)
            path = Path(directory) / 'model.npz'
            model.save(path)
            loaded = image.Model.load(path)
            features = extractor.one(image.crop_roi(image.image_read(data.path(data.rows[0])), 75))
            np.testing.assert_allclose(loaded.forward(features), model.forward(features))
            self.assertAlmostEqual(float(loaded.forward(features).sum()), 1, places=5)
            self.assertEqual(loaded.roi, 75)

    def test_legacy_npz_and_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'legacy.npz'
            arrays = dict(mean=np.zeros(76), std=np.ones(76), w1=np.zeros((76,64)),
                          b1=np.zeros(64), w2=np.zeros((64,2)), b2=np.zeros(2))
            np.savez_compressed(path, meta=np.array(json.dumps({'schema':1,'mode':'lite','labels':['a','b']})), **arrays)
            model = image.Model.load(path)
            self.assertEqual((model.roi, model.threshold, model.margin), (100,.7,.15))
            self.assertFalse(image.decide(model.labels, [.51,.49])['accepted'])
            self.assertTrue(image.decide(model.labels, [.9,.1])['accepted'])
            for invalid in ([2,-1], [float('nan'), 1], [True, False]):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    image.decide(model.labels, invalid)
            for invalid in ([0]*75, [float('inf')]*76, [True]*76):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    model.forward(invalid)

    def test_manifest_and_training_reject_path_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'dataset.json').write_text('{"schema":1,"schema":1,"samples":[]}', encoding='utf-8')
            with self.assertRaises(ValueError): image.Dataset(root)
            (root/'dataset.json').unlink()
            data = image.Dataset(root)
            data.demo(n=3)
            rows = [dict(row) for row in data.rows]
            rows[0]['id'] = '../../outside'
            with self.assertRaises(ValueError): image.train(root, rows, epochs=1)
            with self.assertRaises(ValueError): data.path(rows[0])

    def test_npz_rejects_duplicates_unknown_arrays_and_oversized_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'bad.npz'
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('meta.npy', b'invalid')
                archive.writestr('unexpected.npy', b'invalid')
            with self.assertRaises(ValueError): image.Model.load(path)
            arrays=dict(mean=np.zeros(76),std=np.ones(76),w1=np.zeros((76,64)),b1=np.zeros(64),w2=np.zeros((64,2)),b2=np.zeros(2))
            for meta in ('{"schema":1,"schema":1,"mode":"lite","labels":["a","b"]}',
                         '{"schema":true,"mode":"lite","labels":["a","b"]}',
                         '{"schema":1,"mode":[],"labels":["a","b"]}'):
                np.savez_compressed(path,meta=np.array(meta),**arrays)
                with self.subTest(meta=meta),self.assertRaises(ValueError): image.Model.load(path)
            model=image.Model('lite',['a','b'],**arrays)
            model.save(path)
            with zipfile.ZipFile(path) as archive: members={name:archive.read(name) for name in archive.namelist()}
            huge=io.BytesIO(); np.lib.format.write_array_header_1_0(huge,{'descr':'<f4','fortran_order':False,'shape':(1000000000,)})
            members['mean.npy']=huge.getvalue()
            with zipfile.ZipFile(path,'w') as archive:
                for name,content in members.items(): archive.writestr(name,content)
            with self.assertRaises(ValueError): image.Model.load(path)

    def test_failed_save_keeps_original_file_and_cleans_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'model.npz'; path.write_bytes(b'original')
            model=image.Model('lite',['a','b'],np.zeros(76),np.ones(76),np.zeros((76,64)),np.zeros(64),np.zeros((64,2)),np.zeros(2))
            with patch('ai_robot.learning.image.os.replace',side_effect=OSError('simulated replace failure')):
                with self.assertRaises(OSError): model.save(path)
            self.assertEqual(path.read_bytes(),b'original')
            self.assertEqual(list(Path(directory).iterdir()),[path])

    def test_invalid_dataset_and_cancel(self):
        with tempfile.TemporaryDirectory() as directory:
            data = image.Dataset(directory)
            for label in (True, '', 'x'*41):
                with self.assertRaises(ValueError): data.add(Image.new('RGB',(10,10)),label)
            data.demo(n=3)
            with self.assertRaises(InterruptedError):
                image.train(data.root,data.rows,epochs=1,cancelled=lambda:True)


if __name__ == '__main__': unittest.main()
