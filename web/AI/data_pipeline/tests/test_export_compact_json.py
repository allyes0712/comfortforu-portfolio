import json
import sys
import tempfile
import unittest
from pathlib import Path


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE_ROOT / "worry_generation"))

from export_compact_json import OUTPUT_FIELDS, compact_jsonl, write_json


def full_row(sample_id="sample-1", summary="요약"):
    return {
        "sample_id": sample_id,
        "persona_id": "persona-1",
        "worry": "요즘 일이 잘 풀리지 않아 고민이에요.",
        "summary": summary,
        "emotion_primary": "불안",
        "emotion_secondary": None,
        "predicted_situation_primary": "직장/업무",
        "predicted_situation_secondary": None,
        "quality": {"reason": "내보내면 안 되는 값"},
        "generation_model": "model-name",
    }


class ExportCompactJsonTests(unittest.TestCase):
    def test_compacts_flat_all_results_row(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "all_results.jsonl"
            source.write_text(
                json.dumps(full_row(), ensure_ascii=False) + "\n", encoding="utf-8"
            )

            rows = compact_jsonl(source)

            self.assertEqual(tuple(rows[0]), OUTPUT_FIELDS)
            self.assertEqual(rows[0]["worry"], "요즘 일이 잘 풀리지 않아 고민이에요.")
            self.assertNotIn("quality", rows[0])

    def test_unwraps_checkpoint_and_keeps_latest_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "relabel_checkpoint.jsonl"
            lines = [
                {"sample_id": "sample-1", "combined": full_row(summary="이전 요약")},
                {"sample_id": "sample-1", "combined": full_row(summary="최신 요약")},
            ]
            source.write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in lines),
                encoding="utf-8",
            )

            rows = compact_jsonl(source)

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["summary"], "최신 요약")

    def test_reports_source_line_for_missing_required_field(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "bad.jsonl"
            row = full_row()
            del row["persona_id"]
            source.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, r"bad\.jsonl:1.*persona_id"):
                compact_jsonl(source)

    def test_writes_a_utf8_json_array(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "compact.json"
            write_json(output, [full_row()])
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["summary"], "요약")


if __name__ == "__main__":
    unittest.main()
