import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve.judge_quote_worry_pairs import (
    build_prompt,
    flatten_groups,
    judge_pair,
    validate_judgment,
)


QUOTE = "숨을 쉬고 있는 한, 희망은 있다."


def pair():
    return {
        "quote_id": "0", "quote": QUOTE, "quote_case": "막막한 상태",
        "rank": 1, "sample_id": "w1", "worry": "앞날이 막막해요.",
        "summary": "희망을 찾기 어려워하고 있다.",
    }


class SequenceGenerator:
    def __init__(self, values):
        self.values = iter(values)

    def generate(self, prompt, **kwargs):
        return next(self.values)


def test_flatten_requires_exact_top_k_and_preserves_rank():
    groups = [{
        "quote_id": "0", "quote": QUOTE, "quote_case": "case",
        "candidates": [
            {"rank": 1, "sample_id": "w1", "worry": "a"},
            {"rank": 2, "sample_id": "w2", "worry": "b"},
        ],
    }]
    rows = flatten_groups(groups, 2)
    assert [row["pair_id"] for row in rows] == ["q0-r01-w1", "q0-r02-w2"]


def test_appropriate_response_must_quote_exactly():
    payload = {
        "appropriate": True,
        "reason": "맥락이 맞다.",
        "risk_flags": [],
        "direct_quote": QUOTE,
        "response": "마음이 무거우셨겠어요. 숨을 쉬고 있는 한 희망은 있다.",
    }
    errors = validate_judgment(payload, QUOTE)
    assert "response must contain the exact quote" in errors


def test_judge_retries_and_returns_exact_quote_response():
    invalid = json.dumps({
        "appropriate": True, "reason": "맥락이 맞다.", "risk_flags": [],
        "direct_quote": QUOTE, "response": "희망을 잃지 마세요.",
    }, ensure_ascii=False)
    valid = json.dumps({
        "appropriate": True, "reason": "막막함 속 희망이라는 맥락이 맞다.",
        "risk_flags": [], "direct_quote": QUOTE,
        "response": f"지금 많이 막막하셨겠어요. {QUOTE} 이 말은 지금의 어려움을 가볍게 보자는 뜻이 아니라, 아주 작은 여지를 함께 지켜보자는 의미로 건네고 싶어요.",
    }, ensure_ascii=False)
    result, validation = judge_pair(
        SequenceGenerator([invalid, valid]), pair(), seed=1, max_retries=2
    )
    assert validation["valid"]
    assert validation["attempts"] == 2
    assert result["direct_quote"] == QUOTE
    assert QUOTE in result["response"]
    assert QUOTE in build_prompt(pair())
