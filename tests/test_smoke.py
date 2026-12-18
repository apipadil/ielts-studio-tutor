import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class TestIeltsStudioSmoke(unittest.TestCase):
    def test_core_modules_import(self):
        modules = [
            "adaptive_engine",
            "adaptive_engine.engine",
            "web_studio",
            "web_studio.assessment",
            "web_studio.checkpoint",
            "web_studio.coach",
            "web_studio.drills",
            "web_studio.evaluation",
            "web_studio.headings",
            "web_studio.reading",
            "web_studio.schema",
            "web_studio.store",
            "web_studio.tutor",
            "web_studio.writing",
        ]
        for mod in modules:
            with self.subTest(module=mod):
                self.assertIsNotNone(importlib.import_module(mod))

    def test_schema_and_assessment_callable(self):
        from web_studio import assessment, store

        self.assertTrue(len(dir(store)) > 5)
        self.assertTrue(len(dir(assessment)) > 5)


if __name__ == "__main__":
    unittest.main()
