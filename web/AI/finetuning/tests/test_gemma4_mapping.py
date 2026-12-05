from __future__ import annotations

import json
import unittest
from pathlib import Path


FINETUNING_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = FINETUNING_ROOT.parent


class Gemma4MappingTests(unittest.TestCase):
    def test_pipeline_roles_are_pinned(self):
        config = json.loads((AI_ROOT / "data_pipeline" / "configs" / "gemma4.json").read_text(encoding="utf-8"))
        for role in ("generation", "analysis"):
            selected = config["models"][role]
            self.assertEqual(selected["backend"], "ollama")
            self.assertEqual(selected["name_or_path"], "gemma4:26b")
            self.assertEqual(selected["ollama_url"], "http://127.0.0.1:11434/api/generate")
            self.assertFalse(selected["enable_thinking"])
        self.assertEqual(config["models"]["finetuning"]["name_or_path"], "google/gemma-4-E2B-it")
        self.assertTrue(config["models"]["finetuning"]["revision"])

    def test_training_targets_only_language_model(self):
        config = json.loads((FINETUNING_ROOT / "configs" / "base.json").read_text(encoding="utf-8"))
        self.assertEqual(config["model"]["auto_model_class"], "multimodal_lm")
        target = config["experiments"][0]["target_modules"]
        self.assertIn("language_model", target)
        self.assertNotIn("audio_tower", target)
        self.assertNotIn("vision_tower", target)


if __name__ == "__main__":
    unittest.main()
