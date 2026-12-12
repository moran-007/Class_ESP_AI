"""Grouped landmark learning, data-only persistence and explicit camera assets."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import numpy as np
from ai_robot.learning import gesture as g
from ai_robot.gesture_camera import Landmarker


class GestureTests(unittest.TestCase):
    def test_demo_training_and_group_independence(self):
        for mode in ('hand','pose'):
            with self.subTest(mode=mode):
                ds=g.demo_dataset(mode);parts=g.split(ds)
                self.assertEqual([len(p) for p in parts],[54,18,18])
                groups=[{s.group for s in p} for p in parts]
                self.assertFalse(groups[0]&groups[1] or groups[0]&groups[2] or groups[1]&groups[2])
                model,report=g.train(ds)
                self.assertEqual(report['test']['total'],18)
                self.assertEqual(report['test']['accuracy'],1)
                self.assertEqual(g.Predictor(model).predict(parts[2][0].feature)['label'],parts[2][0].label)

    def test_dimensions_translation_scale_and_aspect(self):
        points=np.array(g.demo_points('hand',g.demo_labels('hand')[0]))
        feature=g.vector('hand',points,640,480)
        self.assertEqual(len(feature),42)
        np.testing.assert_allclose(feature,g.vector('hand',points*.7+.1,640,480),atol=1e-12)
        distorted=points.copy();distorted[:,0]*=.5
        np.testing.assert_allclose(feature,g.vector('hand',distorted,1280,480),atol=1e-12)
        self.assertEqual(len(g.vector('pose',g.demo_points('pose',g.demo_labels('pose')[0]),640,480)),44)

    def test_rejection_and_invalid_numeric_inputs(self):
        ds=g.demo_dataset('hand');model,_=g.train(ds);pred=g.Predictor(model)
        self.assertFalse(pred.predict([9.0]*42)['accepted'])
        for feature in [[True]+[0.0]*41,['0']*42,[float('nan')]*42]:
            with self.subTest(feature=feature[0]),self.assertRaises(ValueError):pred.predict(feature)
        for values in [(True,.45),(.6,float('nan')),(.6,11)]:
            with self.subTest(values=values),self.assertRaises(ValueError):pred.predict(ds.samples[0].feature,*values)
        points=g.demo_points('pose',g.demo_labels('pose')[0])
        with self.assertRaises(ValueError):g.vector('pose',points,640,480,visibility=[0]*33)

    def test_dataset_batch_label_ids_and_seed_validation(self):
        ds=g.demo_dataset('hand');first=ds.samples[0]
        for rows in [(first,first),(first,replace(ds.samples[1],label='another')),
                     (replace(first,feature=('0',)*42),)]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):g.validate_dataset(replace(ds,samples=rows))
        with self.assertRaises(ValueError):g.split(ds,True)
        with self.assertRaises(ValueError):g.label_ok('\ud800')

    def test_model_and_dataset_roundtrip_source_schema_compatible(self):
        ds=g.demo_dataset('pose');model,_=g.train(ds)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'data.json';g.save_dataset(path,ds)
            self.assertEqual(g.load_dataset(path),ds)
            g.save_model(path,model);self.assertEqual(g.load_model(path),model)
            with self.assertRaises(ValueError):g.load_dataset(path)
            data=g.load(path);data['schema_version']=True;g.dump(path,data)
            with self.assertRaises(ValueError):g.load_model(path)

    def test_strict_json_and_eight_mib_atomic_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'data.json'
            for raw in ['{"a":1,"a":2}','{"a":NaN}','{"a":Infinity}','{"a":1e999}']:
                path.write_text(raw,encoding='utf-8')
                with self.subTest(raw=raw),self.assertRaises(ValueError):g.load(path)
            data={'large':'x'*(3*1024*1024)};g.dump(path,data)
            self.assertEqual(g.load(path),data)
            with self.assertRaises(ValueError):g.dump(path,{'too_large':'x'*g.MAX_FILE})
            self.assertEqual(g.load(path),data)
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_model_assets_are_explicit_before_any_framework_import(self):
        with self.assertRaises(FileNotFoundError):Landmarker('hand')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'untrusted.task';path.write_bytes(b'untrusted')
            with self.assertRaises(ValueError):Landmarker('hand',model_path=path)
            with self.assertRaises(ValueError):Landmarker('hand',True,model_path=path,trusted=True)

    def test_only_registered_virtual_tool_actions(self):
        self.assertEqual(g.mapped_action('label',{'label':'开心'}),{'action':'face','expression':'happy'})
        self.assertIsNone(g.mapped_action('label',{'label':'unregistered'}))


if __name__=='__main__':unittest.main()
