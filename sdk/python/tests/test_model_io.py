"""Bounded JSON model files are data, never executable model objects."""
import json
from pathlib import Path
import tempfile
import unittest

from ai_robot.model_io import read_json, write_json


class ModelIOTests(unittest.TestCase):
    def test_explicit_write_limit_preserves_default_and_atomicity(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'dataset.json'
            value = {'sample': 'x' * (2*1024*1024)}
            with self.assertRaises(ValueError):
                write_json(path, value)
            self.assertFalse(path.exists())
            write_json(path, value, max_bytes=8*1024*1024)
            self.assertEqual(read_json(path, max_bytes=8*1024*1024), value)
            before = path.read_bytes()
            for limit in [True, 0, -1, 20]:
                with self.assertRaises(ValueError):
                    write_json(path, value, max_bytes=limit)
                self.assertEqual(path.read_bytes(), before)

    def test_roundtrip_and_invalid_save_preserve_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            write_json(path, {"version": 1, "name": "个人模型"})
            self.assertEqual(read_json(path), {"version": 1, "name": "个人模型"})
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                write_json(path, {"value": float("nan")})
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_strict_json_and_byte_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            for text in ['{"k":1,"k":3}', '{"x":NaN}', '{"x":Infinity}', '{"x":1e999}']:
                path.write_text(text, encoding="utf-8")
                with self.subTest(text=text), self.assertRaises(ValueError):
                    read_json(path)
            path.write_text(json.dumps({"samples": "x" * 100}), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_json(path, max_bytes=20)
            with self.assertRaises(ValueError):
                read_json(path, max_bytes=True)


if __name__ == "__main__":
    unittest.main()
