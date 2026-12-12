import importlib
import sys
import tempfile
import unittest
from pathlib import Path


class LauncherTests(unittest.TestCase):
    def test_catalog_and_check_are_headless(self):
        from ai_maker_labs.__main__ import catalog, check
        self.assertEqual(set(catalog()), {'knn', 'image', 'evaluation', 'vision', 'gesture',
                                         'sound', 'text', 'multimodal', 'knowledge', 'robot', 'agent', 'hardware'})
        was_imported = 'ai_maker_labs.knn' in sys.modules
        result = check('knn')
        self.assertEqual(result['lab'], 'knn')
        self.assertTrue(result['available'])
        self.assertEqual('ai_maker_labs.knn' in sys.modules, was_imported)

    def test_workspaces_are_explicit_and_separate(self):
        from ai_maker_labs.workspace import Workspace
        with tempfile.TemporaryDirectory() as folder:
            first = Workspace(Path(folder), 'knn')
            second = Workspace(Path(folder), 'sound')
            self.assertNotEqual(first.path, second.path)
            self.assertTrue(first.path.is_dir())
            self.assertEqual(first.file('sensor_data.csv').parent, first.path)
            with self.assertRaises(ValueError):
                first.file('../outside')


if __name__ == '__main__':
    unittest.main()
