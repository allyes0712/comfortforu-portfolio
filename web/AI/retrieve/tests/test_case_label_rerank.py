import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve.case_label_rerank import (
    CaseLabelRerankConfig,
    rerank_quote_candidates,
    score_case_label_pair,
)


def test_case_similarity_is_base_and_shared_labels_are_bonuses():
    worry = {
        "sample_id": "w1", "worry": "worry", "summary": "case",
        "situation": ["자아"], "emotion": ["불안"],
        "behavior": "KEEP", "solution": "Hope Induction",
    }
    quote = {
        "quote_id": "q1", "quote": "quote", "case": "case",
        "situation": ["자아"], "emotion": ["불안"],
        "behavior": "KEEP", "solution": "Hope Induction",
    }
    result = score_case_label_pair(worry, quote, 0.7)
    assert result["components"] == pytest.approx({
        "case": 0.7, "situation": 0.1, "emotion": 0.1,
        "behavior": 0.1, "solution": 0.1,
    })
    assert result["label_bonus"] == pytest.approx(0.4)
    assert result["final_score"] == pytest.approx(1.1)


def test_label_bonus_can_rerank_case_candidates():
    quote = {"quote_id": "q", "quote": "quote", "case": "case", "situation": ["자아"]}
    candidates = [
        ({"sample_id": "higher", "worry": "a", "summary": "a", "situation": ["가족"]}, 0.80),
        ({"sample_id": "matched", "worry": "b", "summary": "b", "situation": ["자아"]}, 0.75),
    ]
    result = rerank_quote_candidates(quote, candidates, CaseLabelRerankConfig(top_k=2))
    assert [row["sample_id"] for row in result] == ["matched", "higher"]
    assert [row["rank"] for row in result] == [1, 2]


def test_missing_labels_receive_no_bonus_and_config_is_validated():
    result = score_case_label_pair({}, {}, 0.5)
    assert result["final_score"] == pytest.approx(0.5)
    assert result["label_bonus"] == 0
    with pytest.raises(ValueError):
        CaseLabelRerankConfig(top_k=0)
    with pytest.raises(ValueError):
        score_case_label_pair({}, {}, 2.0)
