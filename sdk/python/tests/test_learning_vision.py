"""Original-frame visual results, transparent HSV rules and local asset guards."""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import numpy as np
from ai_robot.learning import vision as v


class VisionTests(unittest.TestCase):
    def test_base_import_has_no_visual_frameworks(self):
        subprocess.run([sys.executable, '-c', "import ai_robot; import ai_robot.gesture_camera; from ai_robot.learning import vision; import sys; assert all(n not in sys.modules for n in ('cv2','mediapipe','ultralytics','torch','tkinter'))"],
                       check=True, env=os.environ.copy(), capture_output=True, text=True)

    def test_hsv_demo_filter_empty_and_no_fake_confidence(self):
        frame=v.demo_frame(); detector=v.ColorDetector()
        detections=detector.detect(frame,v.Settings())
        self.assertEqual(len(detections),5)
        self.assertTrue(all(d.score is None for d in detections))
        self.assertEqual(len(detector.detect(frame,v.Settings(label_filter='RED'))),2)
        self.assertEqual(detector.detect(np.zeros_like(frame),v.Settings()),[])

    def test_original_xyxy_to_sdk_xywh_preserves_pixels_and_rule_semantics(self):
        frame=np.zeros((20,40,3),np.uint8)
        instant=time.monotonic()
        result=v.to_perception(frame,[v.Detection('red',(2,3,12,18))],
                               frame_id='original-1',source='fixture',captured_at=instant,model_id='hsv-v1')
        self.assertEqual(result.frame.pixels,frame.tobytes())
        self.assertEqual(result.frame.pixel_format,'bgr24')
        self.assertEqual(result.detections[0].bbox,(2,3,10,15))
        self.assertEqual(result.detections[0].score_kind,'not_applicable')
        self.assertIsNone(result.detections[0].score)
        self.assertTrue(result.is_fresh(1))
        with self.assertRaises(ValueError):
            v.to_perception(frame,[v.Detection('red',(0,0,41,20))],frame_id='bad',source='fixture',captured_at=instant,model_id='hsv')

    def test_geometry_crop_and_annotate_do_not_change_source(self):
        frame=v.demo_frame(); original=frame.copy(); detection=v.Detection('object',(1,2,11,22),.8,0)
        self.assertEqual(v.normalize_box([-1.2,2.1,11.3,24.9],20,30),(0,2,12,25))
        self.assertEqual(v.crop(frame,detection).shape,(20,10,3))
        self.assertEqual(detection.as_dict(640,480)['size_wh'],[10,20])
        v.annotate(frame,[detection]); np.testing.assert_array_equal(frame,original)
        self.assertEqual(v.box_iou((0,0,10,10),(5,0,15,10)),1/3)

    def test_yolo_adapter_validates_and_keeps_original_coordinates(self):
        class Tensor:
            def __init__(self,values):self.values=values
            def cpu(self):return self
            def tolist(self):return self.values
        class Boxes:
            xyxy=Tensor([[2.1,3.2,20.4,30.1]])
            conf=Tensor([.9]); cls=Tensor([0.0])
        class Result:
            boxes=Boxes(); names={0:'object'}
        detections=v.parse_yolo_result(Result(),100,80,v.Settings(min_area=1,imgsz=320))
        self.assertEqual(detections[0].box,(2,3,21,31))
        Result.boxes.conf=Tensor([float('nan')])
        with self.assertRaises(ValueError):v.parse_yolo_result(Result(),100,80,v.Settings())

    def test_no_implicit_model_loading_or_download(self):
        with self.assertRaises(FileNotFoundError):v.YoloDetector()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'untrusted.pt';path.write_bytes(b'untrusted')
            with self.assertRaises(ValueError):v.YoloDetector(path)
            with self.assertRaises(ValueError):v.YoloDetector(path,trusted=True,sha256='0'*64)

    def test_invalid_frames_boxes_settings_and_scores(self):
        for frame in [np.zeros((2,2),np.uint8),np.zeros((2,2,3),float),np.zeros((0,2,3),np.uint8)]:
            with self.subTest(frame=frame.shape),self.assertRaises(ValueError):v.checked_frame(frame)
        for kwargs in [{'conf':True},{'iou':float('nan')},{'imgsz':True},{'min_area':0},{'label_filter':'\ud800'}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):v.Settings(**kwargs)
        for kwargs in [{'box':(0,0,0,1)},{'box':(0,0,1,1),'score':True},{'box':(0,0,1,1),'score':float('nan')}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):v.Detection('x',**kwargs)

    def test_exports_and_spreadsheet_strings(self):
        frame=np.zeros((20,20,3),np.uint8)
        data=v.report(frame,[v.Detection('=label',(0,0,20,20))],'fixture','@engine',v.Settings(min_area=1),0,'=frame',1)
        self.assertEqual(data['count_error'],0)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.json';v.save_report(path,data)
            self.assertIn('box_xyxy',path.read_text(encoding='utf-8'))
            path=Path(folder)/'report.csv';v.save_csv(path,data)
            with path.open(encoding='utf-8-sig',newline='') as source:row=list(csv.reader(source))[1]
            self.assertEqual(row[:3],["'=frame","'@engine","'=label"])
            path=Path(folder)/'frame.png';v.save_image(path,frame)
            np.testing.assert_array_equal(v.read_image(path),frame)


if __name__=='__main__':unittest.main()
