import sys
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
FINETUNING_SRC = AI_ROOT.parent / "finetuning" / "src"
sys.path.insert(0, str(AI_ROOT))
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(AI_ROOT / "worry_generation" / "nemotron_generation"))

from run_nemotron_pilot import (
    normalize_worry,
    select_diverse_personas,
    text_similarity,
    validate_num_samples,
)


class NemotronPilotTests(unittest.TestCase):
    def test_default_scale_is_allowed(self):
        validate_num_samples(10)

    def test_more_than_100_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "safety limit"):
            validate_num_samples(101)

    def test_selection_is_reproducible_and_traceable(self):
        candidates = [
            {
                "source_index": index,
                "uuid": f"persona-{index}",
                "age": 20 + index * 5,
                "occupation": f"job-{index}",
                "family_type": f"family-{index % 4}",
                "province": f"region-{index % 5}",
                "sex": "여자" if index % 2 else "남자",
            }
            for index in range(20)
        ]
        first = select_diverse_personas(candidates, 10, 3407)
        second = select_diverse_personas(candidates, 10, 3407)
        self.assertEqual(
            [item["source_index"] for item in first],
            [item["source_index"] for item in second],
        )
        self.assertEqual(len({item["source_index"] for item in first}), 10)
        self.assertEqual(len({item["uuid"] for item in first}), 10)

    def test_normalization_and_similarity_detect_repeated_text(self):
        self.assertEqual(normalize_worry(" 같은 고민! "), "같은고민")
        self.assertAlmostEqual(text_similarity("계속 같은 고민이에요", "계속 같은 고민이에요"), 1.0)
        self.assertLess(text_similarity("취업이 불안해요", "가족과 다퉜어요"), 0.5)


if __name__ == "__main__":
    unittest.main()
