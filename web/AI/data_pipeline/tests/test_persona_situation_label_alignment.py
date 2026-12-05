import sys
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT / "evaluate"))

from persona_situation_label_alignment import comparison, label_pair


class PersonaSituationLabelAlignmentTests(unittest.TestCase):
    def test_reads_final_result_label_fields(self):
        row = {
            "target_situation": "가족",
            "predicted_situation_primary": "친구/지인",
            "predicted_situation_secondary": "가족",
        }
        self.assertEqual(label_pair(row), ("친구/지인", "가족"))
        result = comparison([row])
        self.assertEqual(result["primary_match_count"], 0)
        self.assertEqual(result["inclusive_match_count"], 1)

    def test_reads_candidate_attempt_nested_labels(self):
        row = {
            "target_situation": "자아",
            "predicted_situation": {"primary": "자아", "secondary": None},
        }
        self.assertEqual(label_pair(row), ("자아", None))
        result = comparison([row])
        self.assertEqual(result["primary_match_rate"], 1.0)
        self.assertEqual(result["inclusive_match_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
