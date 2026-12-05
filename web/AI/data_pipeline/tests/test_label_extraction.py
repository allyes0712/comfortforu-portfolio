import json
import sys
import unittest
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from label_extraction import extract_worry_labels


class FakeGenerator:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def generate(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        return next(self.responses)


class LabelExtractionTests(unittest.TestCase):
    def test_retries_invalid_json_and_returns_primary_secondary_labels(self):
        summary = {"summary": "시험에 불합격해 좌절감을 느끼고 있다."}
        emotion = {"primary": "좌절", "secondary": None}
        situation = {"primary": "실패/미달", "secondary": "과업/성취"}
        generator = FakeGenerator([
            "not-json",
            json.dumps(summary, ensure_ascii=False),
            json.dumps(emotion, ensure_ascii=False),
            json.dumps(situation, ensure_ascii=False),
        ])

        payload, validation = extract_worry_labels(
            generator,
            "시험에서 떨어져서 속상하다.",
            seed=100,
            max_retries=2,
        )

        self.assertEqual(payload, {
            "summary": summary["summary"],
            "emotion": emotion,
            "situation": situation,
        })
        self.assertTrue(validation["valid"])
        self.assertEqual(validation["attempts"], 4)
        self.assertEqual(set(validation["stages"]), {"summary", "emotion", "situation"})
        self.assertEqual(generator.calls[0][1]["seed"], 100)
        self.assertEqual(generator.calls[1][1]["seed"], 101)
        self.assertEqual(generator.calls[2][1]["seed"], 1100)
        self.assertEqual(generator.calls[3][1]["seed"], 2100)
        self.assertIn("이전 출력 검증 오류", generator.calls[1][0])
        self.assertIn("대표적인 심리 상황", generator.calls[0][0])
        self.assertIn("원문의 문장을 그대로 복사", generator.calls[0][0])
        self.assertIn("사회복지사 1급 시험", generator.calls[0][0])
        self.assertIn("자격시험에서 기대한 결과", generator.calls[0][0])
        self.assertIn("열등감/비교: 타인과 비교", generator.calls[2][0])
        self.assertNotIn("Situation 라벨 정의", generator.calls[2][0])
        self.assertIn("Situation 라벨 정의", generator.calls[3][0])
        self.assertNotIn("허용 라벨과 정의", generator.calls[3][0])


if __name__ == "__main__":
    unittest.main()
