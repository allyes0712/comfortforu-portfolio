import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.schema_v2 import (
    SITUATION_DEFINITIONS,
    SITUATION_LABELS,
    parse_intervention_response,
    parse_understanding_response,
    validate_intervention,
    validate_understanding,
)


VALID_UNDERSTANDING = {
    "summary": "취업 준비가 길어지며 압박감을 느끼고 있다.",
    "emotion": {"primary": "압박감", "secondary": None},
    "situation": {"primary": "과업/성취", "secondary": None},
}


class SchemaV2Tests(unittest.TestCase):
    def test_every_situation_has_a_definition_without_changing_labels(self):
        self.assertEqual(tuple(SITUATION_DEFINITIONS), SITUATION_LABELS)
        self.assertEqual(len(SITUATION_LABELS), 13)

    def test_primary_with_null_secondary_is_valid(self):
        self.assertEqual(validate_understanding(VALID_UNDERSTANDING), [])

    def test_same_primary_and_secondary_is_invalid(self):
        payload = {
            **VALID_UNDERSTANDING,
            "emotion": {"primary": "불안", "secondary": "불안"},
        }
        self.assertTrue(any("must differ" in error for error in validate_understanding(payload)))

    def test_unknown_emotion_is_invalid(self):
        payload = {
            **VALID_UNDERSTANDING,
            "emotion": {"primary": "질투", "secondary": None},
        }
        self.assertTrue(any("invalid emotion.primary" in error for error in validate_understanding(payload)))

    def test_parser_extracts_valid_understanding_json(self):
        response = f"결과입니다. {VALID_UNDERSTANDING!r}".replace("'", '"').replace("None", "null")
        parsed = parse_understanding_response(response)
        self.assertTrue(parsed["valid"])
        self.assertEqual(parsed["payload"]["emotion"]["secondary"], None)

    def test_intervention_rejects_legacy_mode(self):
        payload = {
            "support_strategy": "PSYCHOLOGICAL_RELIEF",
            "actions": [{
                "mode": "SUPPORT",
                "direction": "START",
                "target": "ROUTINE",
                "reason": "수면 시간을 일정하게 정한다.",
            }],
        }
        errors = validate_intervention(payload)
        self.assertTrue(any("unexpected actions[0].mode" in error for error in errors))

    def test_intervention_requires_one_or_two_actions(self):
        payload = {"support_strategy": "SELF_ACCEPTANCE", "actions": []}
        self.assertTrue(any("1-2" in error for error in validate_intervention(payload)))

    def test_intervention_parser_accepts_per_action_direction(self):
        response = (
            '{"support_strategy":"HOPE_MOTIVATION","actions":['
            '{"direction":"START","target":"SMALL_ACCOMPLISHMENT","reason":"작은 과제를 시작한다."},'
            '{"direction":"CHANGE","target":"PLANNING","reason":"계획의 강도를 조정한다."}]}'
        )
        parsed = parse_intervention_response(response)
        self.assertTrue(parsed["valid"])
        self.assertEqual([item["direction"] for item in parsed["payload"]["actions"]], ["START", "CHANGE"])


if __name__ == "__main__":
    unittest.main()
