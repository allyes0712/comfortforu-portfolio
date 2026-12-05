import importlib.util
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]


class WorryGenerationEntrypointTests(unittest.TestCase):
    def test_canonical_entrypoint_runs_generation_only(self):
        path = AI_ROOT / "worry_generation" / "run_pipeline.py"
        spec = importlib.util.spec_from_file_location("canonical_worries", path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)

        self.assertEqual(module.GENERATOR.name, "persona_situation_panel.py")
        self.assertTrue(callable(module.main))
        self.assertFalse(hasattr(module, "export_dataset"))
        self.assertFalse(hasattr(module, "write_review"))


if __name__ == "__main__":
    unittest.main()
