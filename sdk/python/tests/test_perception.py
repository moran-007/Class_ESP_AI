import unittest
from ai_robot.perception import ClassificationResult, Detection, Frame, PerceptionResult


class PerceptionTests(unittest.TestCase):
    def test_rule_detection_has_no_fabricated_score(self):
        result = Detection('red', None, (0, 0, 10, 10), 'not_applicable')
        self.assertIsNone(result.to_dict()['score'])
        for score, kind in [(1, 'not_applicable'), (None, 'model_score')]:
            with self.assertRaises(ValueError):
                Detection('red', score, (0, 0, 10, 10), kind)
        with self.assertRaises(ValueError):
            ClassificationResult('red', None, 'not_applicable')

    def test_result_semantics_and_empty_detection(self):
        r = ClassificationResult('clap', .8, 'vote_fraction', source='microphone')
        self.assertEqual(r.to_dict()['score_kind'], 'vote_fraction')
        self.assertFalse(r.to_dict()['physical_verified'])
        frame = Frame(b'\0'*12, 2, 2, 'rgb24', frame_id='f1', source='camera')
        result = PerceptionResult(frame, ())
        self.assertEqual(result.to_dict()['detections'], [])
        self.assertEqual(result.frame.frame_id, 'f1')

    def test_finite_scores_and_coordinates(self):
        for score in [float('nan'), float('inf'), True, -1, 1.1]:
            with self.assertRaises(ValueError):
                ClassificationResult('x', score, 'vote_fraction', source='adc')
        for box in [(0,0,-1,2),(0,0,1,float('nan')),(True,0,1,1)]:
            with self.assertRaises(ValueError): Detection('x', .8, box)
        with self.assertRaises(ValueError):
            ClassificationResult('\ud800',.5,'model_score')

    def test_frame_dimensions_bounds_and_result_freshness(self):
        with self.assertRaises(ValueError): Frame(b'x', 2, 2, 'rgb24')
        frame = Frame(b'\0'*12,2,2,'rgb24',captured_at=10.)
        with self.assertRaises(ValueError):
            PerceptionResult(frame,(Detection('x',.8,(1,1,2,2)),))
        result = PerceptionResult(frame,(Detection('x',.8,(0,0,2,2)),))
        self.assertTrue(result.is_fresh(1, now=10.5))
        self.assertFalse(result.is_fresh(1, now=12))
        self.assertFalse(result.is_fresh(1, now=9))


if __name__ == '__main__': unittest.main()
