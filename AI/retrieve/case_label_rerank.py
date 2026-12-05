"""Rerank Quote-Worry case embedding candidates with shared label bonuses."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Iterable

from .records import identifier, matching_solutions, metadata, text


@dataclass(frozen=True)
class CaseLabelRerankConfig:
    top_k: int = 10
    case_weight: float = 1.0
    situation_bonus: float = 0.1
    emotion_bonus: float = 0.1
    behavior_bonus: float = 0.1
    solution_bonus: float = 0.1

    def __post_init__(self) -> None:
        if type(self.top_k) is not int or self.top_k < 1:
            raise ValueError("top_k must be a positive integer")
        for name in (
            "case_weight", "situation_bonus", "emotion_bonus",
            "behavior_bonus", "solution_bonus",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")


def score_case_label_pair(
    worry: dict[str, Any],
    quote: dict[str, Any],
    case_similarity: float,
    config: CaseLabelRerankConfig | None = None,
) -> dict[str, Any]:
    """Score one pair with case cosine as the base and shared labels as bonuses."""
    config = config or CaseLabelRerankConfig()
    if not math.isfinite(case_similarity) or not -1 <= case_similarity <= 1:
        raise ValueError("case_similarity must be finite and between -1 and 1")
    worry_meta, quote_meta = metadata(worry), metadata(quote)
    common = {
        field: sorted(worry_meta[field] & quote_meta[field])
        for field in ("situation", "emotion", "behavior")
    }
    common["solution"] = sorted(
        matching_solutions(worry_meta["solution"], quote_meta["solution"])
    )
    components = {
        "case": case_similarity * config.case_weight,
        "situation": len(common["situation"]) * config.situation_bonus,
        "emotion": len(common["emotion"]) * config.emotion_bonus,
        "behavior": bool(common["behavior"]) * config.behavior_bonus,
        "solution": bool(common["solution"]) * config.solution_bonus,
    }
    label_bonus = sum(value for key, value in components.items() if key != "case")
    return {
        "final_score": sum(components.values()),
        "case_similarity": case_similarity,
        "label_bonus": label_bonus,
        "components": components,
        "matched_labels": common,
        "config": asdict(config),
    }


def rerank_quote_candidates(
    quote: dict[str, Any],
    candidates: Iterable[tuple[dict[str, Any], float]],
    config: CaseLabelRerankConfig | None = None,
) -> list[dict[str, Any]]:
    """Rerank preselected case-similarity candidates for one Quote."""
    config = config or CaseLabelRerankConfig()
    quote_id = identifier(quote.get("quote_id"))
    scored: list[dict[str, Any]] = []
    for worry, similarity in candidates:
        sample_id = text(worry.get("sample_id"))
        if not sample_id:
            raise ValueError("Every Worry candidate requires sample_id")
        score = score_case_label_pair(worry, quote, float(similarity), config)
        scored.append({
            "quote_id": quote_id,
            "sample_id": sample_id,
            "worry": text(worry.get("worry")),
            "summary": text(worry.get("summary")),
            **score,
        })
    scored.sort(
        key=lambda row: (
            -row["final_score"], -row["case_similarity"], row["sample_id"]
        )
    )
    for rank, row in enumerate(scored[: config.top_k], 1):
        row["rank"] = rank
    return scored[: config.top_k]
