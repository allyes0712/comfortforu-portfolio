import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from worry_model.pipeline import build_prompt, parse_and_validate


class PipelineVersionTests(unittest.TestCase):
    def test_v1_prompt_remains_available(self):
        prompt = build_prompt("v1", "analysis", "힘들다")
        self.assertIn("Solution Labels", prompt)
        self.assertIn("Behavior Labels", prompt)

    def test_v2_understanding_prompt_discourages_forced_secondary(self):
        prompt = build_prompt("v2", "understanding", "힘들다")
        self.assertIn("없으면 반드시 null", prompt)
        self.assertNotIn("support_strategy", prompt)

    def test_v2_situation_prompt_keeps_boundary_rules(self):
        prompt = build_prompt("v2", "understanding", "힘들다")
        expected_distinctions = (
            "배우자가 등장한다고 자동으로 가족",
            "명시적인 실패 결과",
            "목표는 있지만 실행과 성과",
            "마감·업무량·수행 일정",
            "이미 잃은 상태",
            "새로운 상태로의 전환",
            "장기간 누적된 부담",
        )
        for distinction in expected_distinctions:
            with self.subTest(distinction=distinction):
                self.assertIn(distinction, prompt)

    def test_v2_intervention_requires_valid_understanding(self):
        with self.assertRaises(ValueError):
            build_prompt("v2", "intervention", "힘들다", {"summary": "불완전"})

    def test_v2_intervention_prompt_has_per_action_direction(self):
        understanding = {
            "summary": "과업 부담으로 지쳤다.",
            "emotion": {"primary": "무기력", "secondary": None},
            "situation": {"primary": "슬럼프/번아웃", "secondary": None},
        }
        prompt = build_prompt("v2", "intervention", "힘들다", understanding)
        self.assertIn("각 action의 direction을 독립적으로 판단", prompt)
        self.assertIn("support_strategy", prompt)

    def test_v1_parser_remains_selectable(self):
        response = (
            '정제 요약: 지친 상태다.\n분석 결과: '
            '{"emotion":["무기력"],"situation":["슬럼프/번아웃"],'
            '"solution":"Psychological Relief","behavior":"STOP"}'
        )
        self.assertTrue(parse_and_validate("v1", "analysis", response)["valid"])


if __name__ == "__main__":
    unittest.main()
