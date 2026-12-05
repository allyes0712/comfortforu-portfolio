import json
import sys
import tempfile
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT / "worry_generation"))

from filter_primary_matches import COMPONENT_FILES, export_dataset


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


class ExportStrictPrimaryDatasetTests(unittest.TestCase):
    def test_exports_primary_matches_and_persona_grouped_splits(self):
        with tempfile.TemporaryDirectory() as temporary:
            run_dir = Path(temporary) / "run"
            output_dir = Path(temporary) / "strict"
            rows = [
                {
                    "sample_id": "p1-s1",
                    "persona_id": "p1",
                    "target_situation": "가족",
                    "predicted_situation_primary": "가족",
                    "predicted_situation_secondary": None,
                },
                {
                    "sample_id": "p1-s2",
                    "persona_id": "p1",
                    "target_situation": "건강",
                    "predicted_situation_primary": "자아",
                    "predicted_situation_secondary": "건강",
                },
                {
                    "sample_id": "p2-s1",
                    "persona_id": "p2",
                    "target_situation": "친구/지인",
                    "predicted_situation_primary": "친구/지인",
                    "predicted_situation_secondary": None,
                },
            ]
            write_jsonl(run_dir / "all_results.jsonl", rows)
            for filename in COMPONENT_FILES:
                write_jsonl(
                    run_dir / filename,
                    [{"sample_id": row["sample_id"], "source": filename} for row in rows],
                )

            manifest = export_dataset(run_dir, output_dir, seed=7)

            self.assertEqual(manifest["kept_count"], 2)
            self.assertEqual(manifest["excluded_count"], 1)
            kept = (output_dir / "all_results.jsonl").read_text(encoding="utf-8")
            excluded = (output_dir / "excluded_secondary_only.jsonl").read_text(
                encoding="utf-8"
            )
            self.assertIn("p1-s1", kept)
            self.assertIn("p2-s1", kept)
            self.assertNotIn("p1-s2", kept)
            self.assertIn("p1-s2", excluded)

            split_personas = []
            for split in ("train", "validation", "test"):
                split_personas.append(set(manifest["splits"]["persona_ids"][split]))
            self.assertFalse(split_personas[0] & split_personas[1])
            self.assertFalse(split_personas[0] & split_personas[2])
            self.assertFalse(split_personas[1] & split_personas[2])


if __name__ == "__main__":
    unittest.main()
