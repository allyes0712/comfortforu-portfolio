import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
FINETUNING_SRC = AI_ROOT.parent / "finetuning" / "src"
sys.path.insert(0, str(AI_ROOT))
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(AI_ROOT / "worry_generation" / "nemotron_generation"))

from run_nemotron_balanced_generation import (
    AGE_BANDS,
    age_band,
    append_jsonl,
    blind_understanding_prompt,
    build_assignments,
    default_output_dir,
    generation_prompt,
    match_status,
    pending_assignments,
    read_jsonl,
    sample_personas_by_age_band,
    validate_scale,
)
from worry_model.schema_v2 import EMOTION_LABELS, SITUATION_LABELS


def fake_persona(index, age):
    return {
        "source_index": index,
        "uuid": f"persona-{index}",
        "age": age,
        "sex": "여자" if index % 2 else "남자",
        "occupation": f"job-{index % 11}",
        "family_type": f"family-{index % 7}",
        "marital_status": "미상",
        "education_level": "대학교 졸업",
        "province": f"province-{index % 5}",
        "district": f"district-{index % 9}",
        "persona": f"persona context {index}",
        "professional_persona": f"work context {index}",
        "family_persona": f"family context {index}",
        "hobbies_and_interests": f"hobby context {index}",
        "career_goals_and_ambitions": f"goal context {index}",
    }


class NemotronBalancedGenerationTests(unittest.TestCase):
    def test_age_band_boundaries(self):
        expected = {19: "19-29", 29: "19-29", 30: "30-39", 69: "60-69", 70: "70+"}
        for value, band in expected.items():
            with self.subTest(value=value):
                self.assertEqual(age_band(value), band)
        self.assertIsNone(age_band(18))

    def test_builds_all_78_cells_with_exact_requested_count_and_unique_personas(self):
        selected = {}
        index = 0
        representative_age = [24, 34, 44, 54, 64, 74]
        for band, age in zip(AGE_BANDS, representative_age):
            selected[band] = []
            for _ in SITUATION_LABELS:
                selected[band].append(fake_persona(index, age))
                index += 1
        rows = build_assignments(selected, per_cell=1, seed=3407)
        self.assertEqual(len(rows), 78)
        self.assertEqual(len({row["persona_id"] for row in rows}), 78)
        self.assertEqual(
            Counter((row["age_band"], row["target_situation"]) for row in rows),
            Counter({(band, situation): 1 for band in AGE_BANDS for situation in SITUATION_LABELS}),
        )

    def test_sampling_controls_age_only_and_keeps_unique_personas(self):
        ages = [24, 34, 44, 54, 64, 74]

        def fetcher(offset, length):
            return {
                "num_rows_total": 1000,
                "rows": [
                    {"row_idx": index, "row": fake_persona(index, age)}
                    for index, age in enumerate(ages)
                ],
            }

        selected, metadata = sample_personas_by_age_band(
            1,
            3407,
            fetcher=fetcher,
            candidate_multiplier=1.0,
            request_interval_seconds=0,
        )
        ids = [row["uuid"] for rows in selected.values() for row in rows]
        self.assertEqual(len(ids), 6)
        self.assertEqual(len(set(ids)), 6)
        self.assertEqual(metadata["sampling_axis"], ["age_band"])
        self.assertFalse(metadata["semantic_persona_matching"])

    def test_generator_prompt_does_not_receive_emotion_taxonomy(self):
        persona = {
            "target_situation": "가족",
            "target_situation_definition": "가족 역할 문제",
            "persona_summary": "연령: 40 / 직업: 사무원",
            "style_hint": "짧은 말투",
        }
        prompt = generation_prompt(persona)
        self.assertNotIn("[Emotion", prompt)
        self.assertTrue(all(f"- {label}:" not in prompt for label in EMOTION_LABELS))

    def test_blind_label_prompt_contains_only_worry_not_metadata(self):
        prompt = blind_understanding_prompt("BLIND_WORRY_ONLY")
        self.assertIn("BLIND_WORRY_ONLY", prompt)
        self.assertNotIn("persona-secret-uuid", prompt)
        self.assertNotIn("target_situation:", prompt)
        self.assertNotIn("age_band:", prompt)

    def test_match_status(self):
        self.assertEqual(match_status("가족", "가족", None)["status"], "KEEP")
        self.assertEqual(match_status("가족", "자아", "가족")["status"], "BOUNDARY")
        self.assertEqual(match_status("가족", "자아", None)["status"], "MISMATCH")

    def test_pending_skips_completed_and_failed_rows(self):
        rows = [{"sample_id": "a"}, {"sample_id": "b"}, {"sample_id": "c"}]
        self.assertEqual(
            pending_assignments(rows, {"a"}, {"b"}),
            [{"sample_id": "c"}],
        )

    def test_jsonl_append_and_truncated_last_line_repair(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            append_jsonl(path, {"sample_id": "a"})
            with path.open("ab") as stream:
                stream.write(b'{"sample_id":')
            self.assertEqual(read_jsonl(path), [{"sample_id": "a"}])
            for line in path.read_text(encoding="utf-8").splitlines():
                self.assertIsInstance(json.loads(line), dict)

    def test_large_run_requires_explicit_confirmation(self):
        validate_scale(1000, False)
        with self.assertRaisesRegex(ValueError, "allow-large-run"):
            validate_scale(1001, False)

    def test_default_output_is_promoted_to_generated_data(self):
        path = default_output_dir(100, 3407)
        self.assertEqual(path.name, "age6_situation13_per100_s3407")
        self.assertIn("data/generated/worries/nemotron_balanced", path.as_posix())


if __name__ == "__main__":
    unittest.main()
