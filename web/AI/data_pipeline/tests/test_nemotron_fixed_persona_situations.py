import sys
import unittest
from collections import Counter
from pathlib import Path

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))
sys.path.insert(0, str(AI_ROOT / "worry_generation" / "nemotron_generation"))
sys.path.insert(0, str(AI_ROOT / "future_worry" / "temporal_grouping"))
sys.path.insert(0, str(AI_ROOT.parent / "finetuning" / "src"))

from run_nemotron_fixed_persona_situations import build_assignments, select_personas
from worry_model.schema_v2 import SITUATION_LABELS


def row(index):
    return {
        "persona_id": f"p{index}", "source_index": index, "sample_id": f"old{index}",
        "age": 20 + index, "age_band": ["19-29", "30-39", "40-49"][index % 3],
        "sex": ["남자", "여자"][index % 2], "occupation": f"job{index % 5}",
        "family_type": f"family{index % 4}", "province": "서울", "persona_summary": f"persona {index}",
        "target_situation": SITUATION_LABELS[index % len(SITUATION_LABELS)], "worry": f"worry {index}",
    }


class FixedPersonaSituationTests(unittest.TestCase):
    def test_selection_is_reproducible_and_target_blind(self):
        rows = [row(i) for i in range(30)]
        first = select_personas(rows, 10, 3407)
        changed = [dict(item, target_situation="CHANGED") for item in rows]
        self.assertEqual([x["persona_id"] for x in first], [x["persona_id"] for x in select_personas(changed, 10, 3407)])
        self.assertEqual([x["persona_id"] for x in first], [x["persona_id"] for x in select_personas(rows, 10, 3407)])

    def test_ten_personas_expand_to_exactly_130_rows(self):
        selected = [row(i) for i in range(10)]
        assignments = build_assignments(selected, 3407)
        self.assertEqual(len(assignments), 130)
        self.assertEqual(Counter(x["persona_id"] for x in assignments), Counter({f"p{i}": 13 for i in range(10)}))
        self.assertTrue(all(Counter(x["target_situation"] for x in assignments if x["persona_id"] == f"p{i}") == Counter(SITUATION_LABELS) for i in range(10)))
        self.assertEqual(sum(x["reuses_source_worry"] for x in assignments), 10)


if __name__ == "__main__":
    unittest.main()
