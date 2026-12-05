import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.quote_candidates import (
    EmbeddingCandidateConfig,
    candidate_sweep,
    select_case_candidates,
)


def worries():
    return [
        {"sample_id": "b", "summary": "b"},
        {"sample_id": "a", "summary": "a"},
        {"sample_id": "c", "summary": "c"},
    ]


def test_selects_by_case_similarity_then_sample_id():
    selected = select_case_candidates(
        worries(), [0.8, 0.8, 0.7], EmbeddingCandidateConfig(2)
    )
    assert [(row["sample_id"], score) for row, score in selected] == [
        ("a", 0.8), ("b", 0.8)
    ]


def test_candidate_sweep_reports_embedding_and_rerank_costs():
    rows = candidate_sweep(12_647, 262, [20, 50])
    assert [row["pairs_to_rerank"] for row in rows] == [5_240, 13_100]
    assert all(row["worry_embeddings"] == 12_647 for row in rows)


def test_invalid_candidate_inputs_are_rejected():
    with pytest.raises(ValueError):
        EmbeddingCandidateConfig(0)
    with pytest.raises(ValueError, match="count"):
        select_case_candidates(worries(), [0.5])
    with pytest.raises(ValueError, match="between"):
        select_case_candidates(worries(), [0.5, 0.4, 2.0])
