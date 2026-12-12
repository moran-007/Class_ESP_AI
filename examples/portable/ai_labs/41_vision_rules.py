"""合成图像的HSV规则检测，不是语义模型，也不操作硬件。"""
from time import monotonic
from ai_robot.learning import vision


def main():
    captured_at = monotonic()
    frame = vision.demo_frame()
    detector = vision.ColorDetector()
    detections = detector.detect(frame, vision.Settings())
    result = vision.to_perception(frame, detections, frame_id='synthetic-1',
                                 source='synthetic-demo', captured_at=captured_at,
                                 model_id=detector.name)
    print(result.to_dict())
    assert all(item.score is None and item.score_kind == 'not_applicable'
               for item in result.detections)
    print('同进程时效：', result.is_fresh(5))


if __name__ == '__main__':
    main()
