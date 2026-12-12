"""Sound feature/model behavior, including bounded invalid model rejection."""
from pathlib import Path
import tempfile
import unittest

try:
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from ai_robot.learning import sound


@unittest.skipIf(np is None, "optional numpy is not installed")
class SoundLearningTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(2026)
        self.X, self.y = [], []
        for label in sound.LABELS:
            for _ in range(20):
                self.X.append(sound.extract(sound.synth(label, rng)))
                self.y.append(label)

    def test_original_split_predictions_and_roundtrip(self):
        model, matrix, train, test = sound.train_eval(self.X, self.y)
        self.assertEqual((train, test, int(matrix.sum())), (48, 12, 12))
        self.assertGreaterEqual(int(np.trace(matrix)), 10)
        rng = np.random.default_rng(200)
        for label in sound.LABELS:
            self.assertEqual(model.predict(sound.extract(sound.synth(label, rng)))[0], label)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sound.json"
            model.save(path)
            self.assertEqual(sound.KNN.load(path).predict(self.X[0]), model.predict(self.X[0]))

    def test_audio_contract_and_even_k_remains_valid(self):
        self.assertEqual(sound.normalize_audio(np.zeros((96000, 2)), 48000).shape, (sound.N,))
        self.assertTrue(np.isfinite(sound.extract(np.zeros(sound.N))).all())
        self.assertEqual(sound.KNN(self.X, self.y, 2).k, 2)
        for k in (True, "3", 3.2, 0):
            with self.subTest(k=k), self.assertRaises(ValueError):
                sound.KNN(self.X, self.y, k)
        for rate in (True, float("nan"), float("inf"), 0):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                sound.normalize_audio([0.0], rate)

    def test_sdk_audio_clip_is_explicitly_scaled_and_wav_roundtrip(self):
        from ai_robot import AudioClip
        clip = AudioClip((8192).to_bytes(2, "little", signed=True) * sound.N)
        self.assertTrue(np.all(sound.from_audio_clip(clip) == .25))
        self.assertEqual(sound.from_audio_clip(clip).dtype, np.float32)
        with self.assertRaises(ValueError):
            sound.from_audio_clip(clip.pcm)
        rng = np.random.default_rng(7)
        audio = sound.synth("clap", rng)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recording.wav"
            sound.save_wav(path, audio)
            result = sound.load_wav(path)
            self.assertEqual(len(result), sound.N)
            self.assertLess(float(np.max(np.abs(audio - result))), .0001)

    def test_model_rejects_boolean_features_and_legacy_even_k_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            model = sound.KNN(self.X, self.y, 2)
            model.save(path)
            self.assertEqual(sound.KNN.load(path).k, 2)
            content = path.read_text(encoding="utf-8").replace('"k": 2', '"k": true')
            path.write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                sound.KNN.load(path)
        invalid = [list(row) for row in self.X]
        invalid[0][0] = True
        with self.assertRaises(ValueError):
            sound.KNN(invalid, self.y)

    def test_invalid_models_and_derived_overflow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            for text in ['{"version":1,"algorithm":"knn","k":3,"samples":[]}',
                         '{"version":1,"version":1}', '{"X":NaN}']:
                path.write_text(text, encoding="utf-8")
                with self.subTest(text=text), self.assertRaises(ValueError):
                    sound.KNN.load(path)
        with self.assertRaises(ValueError):
            sound.KNN([[1e308] * len(sound.FEATURES)] * 3, list(sound.LABELS))


if __name__ == "__main__":
    unittest.main()
