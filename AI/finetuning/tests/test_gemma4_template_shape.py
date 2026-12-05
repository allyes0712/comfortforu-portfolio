import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.prompting import inference_input_ids


class MappingTokenizer:
    chat_template = "available"

    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        return {"input_ids": [2, 10, 11], "attention_mask": [1, 1, 1]}


class Gemma4TemplateShapeTests(unittest.TestCase):
    def test_batch_encoding_shape_is_normalized_to_ids(self):
        self.assertEqual(inference_input_ids(MappingTokenizer(), "고민"), [2, 10, 11])


if __name__ == "__main__":
    unittest.main()
