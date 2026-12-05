import sys
import unittest
from collections import Counter
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
FINETUNING_SRC = AI_ROOT.parent / "finetuning" / "src"
sys.path.insert(0, str(AI_ROOT))
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(AI_ROOT / "worry_generation" / "nemotron_generation"))

from run_nemotron_situation_65 import (
    PERSONAS_PER_SITUATION,
    SITUATION_DEFINITIONS,
    TOTAL_SAMPLES,
    build_assignments,
    validate_contract,
)
from worry_model.schema_v2 import SITUATION_LABELS


class NemotronSituation65Tests(unittest.TestCase):
    def test_contract_is_schema_v2_13_by_5(self):
        validate_contract()
        self.assertEqual(tuple(SITUATION_DEFINITIONS), SITUATION_LABELS)
        self.assertEqual(PERSONAS_PER_SITUATION, 5)
        self.assertEqual(TOTAL_SAMPLES, 65)

    def test_assignment_has_five_per_situation_and_no_reused_persona(self):
        candidates = [
            {
                "source_index": index,
                "uuid": f"persona-{index}",
                "age": 20 + index % 50,
                "sex": "여자" if index % 2 else "남자",
                "occupation": f"job-{index % 17}",
                "family_type": f"family-{index % 5}",
                "education_level": "대학교 졸업",
                "district": f"district-{index % 9}",
                "province": f"province-{index % 7}",
                "persona": f"persona context {index}",
                "professional_persona": f"professional context {index}",
                "family_persona": f"family context {index}",
                "hobbies_and_interests": f"hobbies context {index}",
                "career_goals_and_ambitions": f"career context {index}",
                "cultural_background": f"culture context {index}",
                "sports_persona": f"sports context {index}",
            }
            for index in range(TOTAL_SAMPLES)
        ]
        rows = build_assignments(candidates, 3413)
        self.assertEqual(len(rows), 65)
        self.assertEqual(len({row["persona_id"] for row in rows}), 65)
        self.assertEqual(
            Counter(row["target_situation"] for row in rows),
            Counter({label: 5 for label in SITUATION_LABELS}),
        )
        self.assertEqual(len({row["sample_id"] for row in rows}), 65)

    def test_assignment_requires_exactly_65_personas(self):
        with self.assertRaisesRegex(ValueError, "Expected 65"):
            build_assignments([], 3413)


if __name__ == "__main__":
    unittest.main()
