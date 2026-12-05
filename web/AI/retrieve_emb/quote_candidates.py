"""Select top case-embedding candidates before label-bonus reranking."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable

import numpy as np


@dataclass(frozen=True)
class EmbeddingCandidateConfig:
    candidates_per_quote: int = 50

    def __post_init__(self) -> None:
        if type(self.candidates_per_quote) is not int or self.candidates_per_quote < 1:
            raise ValueError("candidates_per_quote must be a positive integer")


def select_case_candidates(
    worries: Iterable[dict[str, Any]],
    similarities: Iterable[float],
    config: EmbeddingCandidateConfig | None = None,
) -> list[tuple[dict[str, Any], float]]:
    """Select highest case-cosine candidates with deterministic tie ordering."""
    config = config or EmbeddingCandidateConfig()
    worry_rows = list(worries)
    values = np.asarray(list(similarities), dtype=float)
    if values.ndim != 1 or len(values) != len(worry_rows):
        raise ValueError("Similarity count must match Worry count")
    if not np.isfinite(values).all() or ((values < -1) | (values > 1)).any():
        raise ValueError("Similarities must be finite and between -1 and 1")
    sample_ids = [str(row.get("sample_id") or "") for row in worry_rows]
    if any(not value for value in sample_ids):
        raise ValueError("Every Worry requires sample_id")
    if len(set(sample_ids)) != len(sample_ids):
        raise ValueError("Duplicate Worry sample_id")
    indices = sorted(
        range(len(worry_rows)),
        key=lambda index: (-float(values[index]), sample_ids[index]),
    )[: config.candidates_per_quote]
    return [(worry_rows[index], float(values[index])) for index in indices]


def candidate_sweep(
    worry_count: int,
    quote_count: int,
    candidate_counts: Iterable[int],
) -> list[dict[str, int]]:
    if worry_count < 1 or quote_count < 1:
        raise ValueError("worry_count and quote_count must be positive")
    output: list[dict[str, int]] = []
    for count in candidate_counts:
        config = EmbeddingCandidateConfig(count)
        selected = min(config.candidates_per_quote, worry_count)
        output.append({
            "candidates_per_quote": count,
            "quote_count": quote_count,
            "pairs_to_rerank": selected * quote_count,
            "worry_embeddings": worry_count,
            "quote_embeddings": quote_count,
        })
    return output
