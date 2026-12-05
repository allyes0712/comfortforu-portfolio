import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.migration_v2 import (
    migrate_record,
    normalize_action_target,
    normalize_situation,
    normalize_support_strategy,
)


class MigrationV2Tests(unittest.TestCase):
    def test_renames_failure_situation(self):
        self.assertEqual(normalize_situation("실패/좌절"), "실패/미달")

    def test_merges_motivation_and_hope(self):
        self.assertEqual(normalize_support_strategy("Motivation"), "HOPE_MOTIVATION")
        self.assertEqual(normalize_support_strategy("Hope Induction"), "HOPE_MOTIVATION")

    def test_merges_reality_check_and_normative_guidance(self):
        self.assertEqual(normalize_support_strategy("Reality Check"), "GROUNDING_GUIDANCE")
        self.assertEqual(normalize_support_strategy("Normative Guidance"), "GROUNDING_GUIDANCE")

    def test_normalizes_title_case_action_target(self):
        self.assertEqual(normalize_action_target("Activity"), ("ACTIVITY", None))

    def test_does_not_guess_sns_target(self):
        target, issue = normalize_action_target("SNS")
        self.assertIsNone(target)
        self.assertIn("contextual", issue)

    def test_does_not_copy_behavior_or_mode_to_direction(self):
        analysis = {
            "worry": "계속 무리해서 지쳤다.",
            "case": "과도한 업무로 지친 상태다.",
            "emotion": '["무기력"]',
            "situation": '["슬럼프/번아웃"]',
            "solution": "Psychological Relief",
            "behavior": "STOP",
        }
        action = {
            "input": {"worry": analysis["worry"]},
            "output": {"actions": [{
                "action": "RESTRICT",
                "target": "Activity",
                "reason": "과도한 운동을 줄인다.",
            }]},
        }
        candidate = migrate_record(analysis, action, source_index=0)
        migrated_action = candidate["intervention"]["actions"][0]
        self.assertIsNone(migrated_action["direction"])
        self.assertNotIn("mode", migrated_action)
        self.assertNotIn("action", migrated_action)
        self.assertEqual(candidate["migration"]["legacy"]["behavior_direction"], "STOP")
        self.assertEqual(candidate["migration"]["legacy"]["actions"][0]["mode"], "RESTRICT")


if __name__ == "__main__":
    unittest.main()
