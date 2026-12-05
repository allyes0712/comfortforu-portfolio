import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.metrics_v2 import summarize_intervention, summarize_understanding


class MetricsV2Tests(unittest.TestCase):
    def test_understanding_primary_and_secondary_are_scored_separately(self):
        gold = [{
            "summary": "지친 상태다.",
            "emotion": {"primary": "무기력", "secondary": None},
            "situation": {"primary": "슬럼프/번아웃", "secondary": None},
        }]
        predicted = [{
            "summary": "부담으로 지쳐 있다.",
            "emotion": {"primary": "무기력", "secondary": "좌절"},
            "situation": {"primary": "슬럼프/번아웃", "secondary": None},
        }]
        metrics = summarize_understanding(gold, predicted)
        self.assertEqual(metrics["emotion_primary_accuracy"], 1.0)
        self.assertEqual(metrics["emotion_secondary_accuracy"], 0.0)

    def test_intervention_action_matching_is_order_independent(self):
        first = {"direction": "STOP", "target": "CONTENTS", "reason": "사용 시간을 줄인다."}
        second = {"direction": "START", "target": "ROUTINE", "reason": "수면 습관을 시작한다."}
        gold = [{"support_strategy": "PSYCHOLOGICAL_RELIEF", "actions": [first, second]}]
        predicted = [{"support_strategy": "PSYCHOLOGICAL_RELIEF", "actions": [second, first]}]
        metrics = summarize_intervention(gold, predicted)
        self.assertEqual(metrics["action_direction_target_exact_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
