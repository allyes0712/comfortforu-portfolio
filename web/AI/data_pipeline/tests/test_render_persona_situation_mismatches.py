import sys
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT / "worry_generation"))

from render_review import build_payload, render_html


class RenderPersonaSituationMismatchesTests(unittest.TestCase):
    def test_payload_separates_rejected_priority_and_accepted(self):
        final_rows = [
            {
                "sample_id": "same",
                "target_situation": "가족",
                "predicted_situation_primary": "가족",
                "predicted_situation_secondary": None,
            },
            {
                "sample_id": "different",
                "target_situation": "시간/나이",
                "predicted_situation_primary": "과업/성취",
                "predicted_situation_secondary": "시간/나이",
                "worry": "시간이 부족해 걱정이다.",
            },
        ]
        attempts = [{
            "sample_id": "rejected",
            "status": "LABEL_MISMATCH",
            "target_situation": "가족",
            "predicted_situation": {"primary": "돈/경제", "secondary": None},
            "worry": "생활비 문제로 가족과 다퉜다.",
        }]
        payload = build_payload(final_rows, attempts)
        self.assertEqual(payload["statistics"], {
            "strict_count": 1,
            "excluded_count": 1,
            "rejected_count": 1,
            "accepted_count": 2,
        })
        self.assertEqual(payload["datasets"]["rejected"][0]["primary"], "돈/경제")
        self.assertEqual(payload["datasets"]["excluded"][0]["sample_id"], "different")
        self.assertEqual(payload["datasets"]["strict"][0]["sample_id"], "same")

    def test_html_is_standalone_and_escapes_script_end(self):
        payload = build_payload([
            {
                "sample_id": "case",
                "target_situation": "자아",
                "predicted_situation_primary": "도전/변화",
                "predicted_situation_secondary": "자아",
                "worry": "</script><script>alert(1)</script>",
            }
        ], [])
        html = render_html(payload)
        self.assertIn("<!doctype html>", html.lower())
        self.assertIn("Situation extraction review", html)
        self.assertNotIn("</script><script>alert(1)</script>", html)


if __name__ == "__main__":
    unittest.main()
