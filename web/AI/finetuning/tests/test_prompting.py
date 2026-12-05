import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.prompting import inference_input_ids, training_example


class FakeTokenizer:
    chat_template = "available"

    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        values = [1, 2, 3]
        if len(messages) == 2:
            values += [4, 5, 6]
        elif add_generation_prompt:
            values += [4]
        return values if tokenize else "template"


RECORD = {
    "worry": "아무것도 하기 싫다.",
    "case": "지쳐서 휴식이 필요한 상태다.",
    "emotion": ["무기력"],
    "situation": ["슬럼프/번아웃"],
    "solution": "Psychological Relief",
    "behavior": "STOP",
}


class PromptingTests(unittest.TestCase):
    def test_masks_user_prompt(self):
        example = training_example(FakeTokenizer(), RECORD, max_length=20)
        self.assertEqual(example["input_ids"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(example["labels"], [-100, -100, -100, -100, 5, 6])

    def test_builds_generation_prompt(self):
        self.assertEqual(inference_input_ids(FakeTokenizer(), "고민"), [1, 2, 3, 4])


if __name__ == "__main__":
    unittest.main()
