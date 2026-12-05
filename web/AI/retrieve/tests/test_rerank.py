import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve import HybridRetriever, RerankConfig
from retrieve.records import metadata, matching_solutions
from retrieve.run_rerank import read_records


class Encoder:
    def __init__(self):
        self.calls = []

    def encode(self, texts):
        self.calls.append(texts)
        return [{"near": [1, 0], "far": [0, 1], "case": [1, 0]}[t] for t in texts]


def quote(qid="a", **extra):
    return {"quote_id": qid, "quote": "Take a break", "case": "case", **extra}


def test_legacy_score_and_duplicate_vote_fix():
    encoder = Encoder()
    meta = {"emotion": '["무기력"]', "situation": "['슬럼프/번아웃']",
            "behavior": '"STOP"', "solution": '"Psychological Relief"'}
    engine = HybridRetriever(
        [{"worry": "near", "safe_quote_ids": '["a", "a"]'},
         {"worry": "far", "safe_quote_ids": ["a"]}],
        [quote(**meta)], encoder,
    )
    result = engine.search({"worry": "near", "case": "case", **meta})["top_matches"][0]
    assert result["final_score"] == pytest.approx(1.45)
    assert result["vote_count"] == 2
    assert sum(result["components"].values()) == result["final_score"]
    engine.search({"worry": "far", "case": "case"})
    assert len(encoder.calls) == 4  # Corpus is encoded once, then each query.


def test_only_nearest_safe_candidates_and_no_missing_metadata_bonus():
    engine = HybridRetriever(
        [{"worry": "near", "safe_quote_ids": ["a"]},
         {"worry": "far", "safe_quote_ids": ["b"]}],
        [quote("a"), quote("b")], Encoder(), RerankConfig(candidate_worries=1),
    )
    result = engine.search({"worry": "near", "summary": "case"})
    assert [m["quote_id"] for m in result["top_matches"]] == ["a"]
    assert result["top_matches"][0]["final_score"] == 1


def test_empty_safe_set_produces_no_recommendations():
    engine = HybridRetriever([{"worry": "near", "safe_quote_ids": []}], [quote()], Encoder())
    assert engine.search({"worry": "near", "case": "case"})["top_matches"] == []


def test_current_understanding_and_intervention_match_legacy():
    query = {
        "worry": "near",
        "understanding": {"summary": "case", "situation": {"primary": "실패/미달", "secondary": None},
                          "emotion": {"primary": "좌절", "secondary": None}},
        "intervention": {"support_strategy": "HOPE_MOTIVATION",
                         "actions": [{"direction": "START"}, {"direction": "KEEP"}]},
    }
    engine = HybridRetriever([{"worry": "near", "safe_quote_ids": [1]}],
                             [quote(1, situation=["실패/좌절"], emotion=["좌절"],
                                    behavior="START", solution="Motivation")], Encoder())
    result = engine.search(query)["top_matches"][0]
    assert result["final_score"] == pytest.approx(1.4)
    assert result["quote_id"] == "1"
    assert not matching_solutions({"Motivation"}, {"Hope Induction"})
    assert metadata({"behavior": float("nan")})["behavior"] == set()


@pytest.mark.parametrize("worries,quotes", [
    ([{"worry": "near"}], [quote()]),
    ([{"worry": "near", "safe_quote_ids": ["missing"]}], [quote()]),
    ([{"worry": "near", "safe_quote_ids": []}], [quote(1), quote("1")]),
    ([{"worry": "near", "safe_quote_ids": []}], [quote(case="")]),
])
def test_bad_corpus_fails_before_encoding(worries, quotes):
    encoder = Encoder()
    with pytest.raises(ValueError):
        HybridRetriever(worries, quotes, encoder)
    assert encoder.calls == []


def test_invalid_embeddings_and_config():
    class BrokenEncoder:
        def encode(self, texts):
            return [[0, 0] for _ in texts]

    with pytest.raises(ValueError, match="Zero embeddings"):
        HybridRetriever([{"worry": "near", "safe_quote_ids": []}], [quote()], BrokenEncoder())
    for settings in ({"candidate_worries": 0}, {"vote_bonus": math.nan}, {"top_k": 1.5}):
        with pytest.raises(ValueError):
            RerankConfig(**settings)


def test_jsonl_input(tmp_path):
    path = tmp_path / "quotes.jsonl"
    path.write_text('{"quote_id":"a","quote":"Rest"}\n', encoding="utf-8")
    assert read_records(path) == [{"quote_id": "a", "quote": "Rest"}]
