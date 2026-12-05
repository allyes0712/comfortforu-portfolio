import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.schema import normalize_record, parse_model_response, parse_single, validate_record


class SchemaTests(unittest.TestCase):
    def test_removes_nested_quotes_from_solution(self):
        self.assertEqual(parse_single('"Self-Acceptance"'), "Self-Acceptance")
        self.assertEqual(parse_single('"\\"Psychological Relief\\""'), "Psychological Relief")

    def test_normalizes_existing_csv_shape(self):
        record = normalize_record({
            "worry": "힘들다",
            "case": "지친 상태다.",
            "emotion": '["무기력"]',
            "situation": '["슬럼프/번아웃"]',
            "solution": '"Psychological Relief"',
            "behavior": "STOP",
        })
        self.assertEqual(validate_record(record), [])
        self.assertEqual(record["solution"], "Psychological Relief")

    def test_parses_generated_json_with_nested_solution_quotes(self):
        response = (
            '정제 요약: 잠시 휴식이 필요한 상태다.\n분석 결과: '
            '{"emotion":["무기력"],"situation":["슬럼프/번아웃"],'
            '"solution":"\\"Psychological Relief\\"","behavior":"STOP"}'
        )
        result = parse_model_response(response)
        self.assertTrue(result["json_parse_success"])
        self.assertEqual(result["solution"], "Psychological Relief")
        self.assertEqual(result["case"], "잠시 휴식이 필요한 상태다.")

    def test_rejects_empty_or_overfull_multilabel_fields(self):
        base = {
            "worry": "힘들다",
            "case": "지친 상태다.",
            "emotion": [],
            "situation": ["자아", "과업/성취", "슬럼프/번아웃"],
            "solution": "Psychological Relief",
            "behavior": "STOP",
        }
        errors = validate_record(base)
        self.assertIn("emotion must contain 1-2 labels", errors)
        self.assertIn("situation must contain 1-2 labels", errors)


if __name__ == "__main__":
    unittest.main()
