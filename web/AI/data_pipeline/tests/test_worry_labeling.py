import json
import sys
import tempfile
import unittest
from pathlib import Path


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(PIPELINE_ROOT / "label_extraction"))
sys.path.insert(0, str(PIPELINE_ROOT / "worry_generation"))
sys.path.insert(0, str(PIPELINE_ROOT / "worry_generation" / "nemotron_generation"))
sys.path.insert(0, str(PIPELINE_ROOT.parent / "finetuning" / "src"))

from persona_situation_panel import build_assignments
from run_worry_labeling import run_labeling
from worry_model.schema_v2 import EMOTION_LABELS


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )


class SequenceGenerator:
    def __init__(self, responses: list[str]):
        self.responses = iter(responses)

    def generate(self, prompt: str, **kwargs):
        return next(self.responses)


class WorryLabelingTests(unittest.TestCase):
    def test_label_stage_writes_only_to_labeled_run(self):
        persona = {
            "persona_id": "persona-1", "sample_id": "source-1", "source_index": 1,
            "age": 31, "age_band": "30-39", "sex": "여성", "occupation": "직장인",
            "family_type": "1인 가구", "province": "서울", "persona_summary": "직장인",
        }
        assignment = build_assignments([persona], 3407)[0]
        generated = {
            "sample_id": assignment["sample_id"], "worry": "요즘 이 문제 때문에 걱정돼요.",
            "candidate_index": 1, "generation_validation": {"attempts": 1},
            "generation_model": "generator",
        }
        quality = {
            "sample_id": assignment["sample_id"], "quality": {"accepted": True},
            "judge_model": "judge",
        }
        responses = [
            json.dumps({"summary": "문제 때문에 걱정하고 있다."}, ensure_ascii=False),
            json.dumps({"primary": EMOTION_LABELS[0], "secondary": None}, ensure_ascii=False),
            json.dumps({"primary": assignment["target_situation"], "secondary": None}, ensure_ascii=False),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generation_dir, output_dir = root / "generated", root / "labeled"
            write_jsonl(generation_dir / "personas.jsonl", [assignment])
            write_jsonl(generation_dir / "generated_worries.jsonl", [generated])
            write_jsonl(generation_dir / "quality_judgments.jsonl", [quality])
            write_jsonl(generation_dir / "candidate_attempts.jsonl", [])
            (generation_dir / "run_config.json").write_text(
                json.dumps({"seed": 3407, "generation_model": "generator"}), encoding="utf-8"
            )

            result = run_labeling(
                generation_dir, output_dir, SequenceGenerator(responses),
                label_model="labeler", max_retries=1, max_samples=None, resume=False,
            )

            self.assertEqual(result, 0)
            self.assertTrue((output_dir / "labeled_understanding.jsonl").exists())
            self.assertTrue((output_dir / "all_results.jsonl").exists())
            self.assertTrue((output_dir / "strict_primary" / "manifest.json").exists())
            self.assertTrue((output_dir / "worry_generation_review.html").exists())
            self.assertFalse((generation_dir / "labeled_understanding.jsonl").exists())
            manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "complete")
            self.assertEqual(Path(manifest["generation_dir"]), generation_dir.resolve())


if __name__ == "__main__":
    unittest.main()
