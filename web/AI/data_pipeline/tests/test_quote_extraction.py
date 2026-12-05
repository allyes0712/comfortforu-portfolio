import json
import sys
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from label_extraction import (
    extract_quote_case_situation,
    extract_quote_embedding_profile,
)


class FakeGenerator:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def generate(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        return next(self.responses)


class QuoteExtractionTests(unittest.TestCase):
    def test_extracts_legacy_case_and_two_situations(self):
        generator = FakeGenerator([
            json.dumps({"case": "성과를 위해 자신을 몰아붙여 몸과 마음이 지친 상태다."}, ensure_ascii=False),
            json.dumps({
                "situation": ["슬럼프/번아웃", "과업/성취"],
                "reason": "성과 압박으로 소진된 독자에게 필요한 문구다.",
            }, ensure_ascii=False),
        ])

        payload, validation = extract_quote_case_situation(
            generator,
            "번아웃은 성공을 위해 반드시 치러야 하는 대가가 아닙니다.",
            seed=10,
        )

        self.assertTrue(validation["valid"])
        self.assertEqual(payload["situation"], ["슬럼프/번아웃", "과업/성취"])
        self.assertIn("Quote를 만나기 전", generator.calls[0][0])
        self.assertEqual(generator.calls[0][1]["seed"], 10)
        self.assertEqual(generator.calls[1][1]["seed"], 1010)

    def test_embedding_profile_runs_dependent_stages_in_order(self):
        generator = FakeGenerator([
            json.dumps({"behavior": "STOP", "reason": "과도한 노력을 멈추라는 메시지다."}, ensure_ascii=False),
            json.dumps({"solution": "Psychological Relief", "reason": "쉴 수 있도록 부담을 덜어준다."}, ensure_ascii=False),
            json.dumps({"case": "성과를 위해 쉬지 못해 소진되었고 잠시 멈춰도 괜찮다는 안도를 필요로 한다."}, ensure_ascii=False),
        ])

        payload, validation = extract_quote_embedding_profile(
            generator,
            "잠시 쉬어도 괜찮다.",
            seed=20,
        )

        self.assertTrue(validation["valid"])
        self.assertEqual(payload["behavior"], "STOP")
        self.assertEqual(payload["solution"], "Psychological Relief")
        self.assertIn("[Behavior]\nSTOP", generator.calls[1][0])
        self.assertIn("[Solution]\nPsychological Relief", generator.calls[2][0])
        self.assertEqual(generator.calls[2][1]["seed"], 2020)


if __name__ == "__main__":
    unittest.main()
