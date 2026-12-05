import unittest
from collections import Counter
from pathlib import Path
import sys


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(PIPELINE_ROOT / "worry_generation"))
sys.path.insert(0, str(PIPELINE_ROOT / "worry_generation" / "nemotron_generation"))
sys.path.insert(0, str(PIPELINE_ROOT.parent / "finetuning" / "src"))

from persona_situation_panel import (
    assert_resume_config,
    build_assignments,
    quality_passes,
    select_personas,
    split_personas,
    validate_quality_judgment,
)
from worry_model.schema_v2 import SITUATION_LABELS


def source_row(index: int) -> dict:
    return {
        "persona_id": f"persona-{index}", "sample_id": f"source-{index}",
        "source_index": index, "age": 20 + index,
        "age_band": ("19-29", "30-39", "40-49")[index % 3],
        "sex": ("여성", "남성")[index % 2], "occupation": f"job-{index % 7}",
        "family_type": f"family-{index % 4}", "marital_status": "미혼",
        "education_level": "고등학교", "province": "서울", "district": "중구",
        "persona_summary": f"persona summary {index}",
    }


def valid_quality() -> dict:
    return {
        "persona_consistency": 2, "persona_grounding": 1,
        "target_situation_fidelity": 2, "naturalness": 2, "single_worry_focus": 2,
        "unsupported_fact": False, "demographic_stereotype": False,
        "overall_valid": True, "failure_reasons": [],
        "reason": "자연스럽고 목표 상황에 충실하다.",
    }


class PersonaSituationPanelTests(unittest.TestCase):
    def test_selection_is_reproducible(self):
        rows = [source_row(index) for index in range(40)]
        first = select_personas(rows, 12, 3407)
        second = select_personas(rows, 12, 3407)
        self.assertEqual([r["persona_id"] for r in first], [r["persona_id"] for r in second])

    def test_every_persona_gets_every_situation(self):
        selected = [source_row(index) for index in range(5)]
        assignments = build_assignments(selected, 3407)
        self.assertEqual(len(assignments), 5 * len(SITUATION_LABELS))
        for persona in selected:
            labels = Counter(
                row["target_situation"] for row in assignments
                if row["persona_id"] == persona["persona_id"]
            )
            self.assertEqual(labels, Counter(SITUATION_LABELS))

    def test_quality_gate_rejects_unsupported_fact(self):
        payload = valid_quality()
        self.assertEqual(validate_quality_judgment(payload), [])
        self.assertTrue(quality_passes(payload))
        payload["unsupported_fact"] = True
        self.assertFalse(quality_passes(payload))

    def test_persona_split_has_no_overlap(self):
        splits = split_personas([f"p{index:04d}" for index in range(1000)], 3407)
        self.assertEqual(
            {name: len(values) for name, values in splits.items()},
            {"train": 800, "validation": 100, "test": 100},
        )
        self.assertFalse(set(splits["train"]) & set(splits["validation"]))
        self.assertFalse(set(splits["train"]) & set(splits["test"]))
        self.assertFalse(set(splits["validation"]) & set(splits["test"]))

    def test_resume_rejects_a_changed_seed(self):
        existing = {
            "input": "input.jsonl", "num_personas": 1000, "seed": 3407,
            "generation_model": "generator", "judge_model": "judge", "schema_version": "v2",
        }
        with self.assertRaisesRegex(ValueError, "seed"):
            assert_resume_config(existing, dict(existing, seed=99))


if __name__ == "__main__":
    unittest.main()
