"""Rules from semantic/final_pipeline.ipynb, with explicit score components."""
from dataclasses import asdict, dataclass
import math

import numpy as np

from .records import context, identifier, matching_solutions, metadata, safe_ids, text


@dataclass(frozen=True)
class RerankConfig:
    candidate_worries: int = 50
    top_k: int = 5
    worry_weight: float = 0.5
    case_weight: float = 0.5
    vote_bonus: float = 0.05
    behavior_bonus: float = 0.1
    situation_bonus: float = 0.1
    emotion_bonus: float = 0.1
    solution_bonus: float = 0.1

    def __post_init__(self):
        for key in ("candidate_worries", "top_k"):
            value = getattr(self, key)
            if type(value) is not int or value < 1:
                raise ValueError(f"{key} must be a positive integer")
        for key, value in asdict(self).items():
            if key not in {"candidate_worries", "top_k"}:
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"{key} must be finite and nonnegative")


def normalized(vectors, count):
    array = np.asarray(vectors, dtype=float)
    if array.ndim != 2 or array.shape[0] != count or array.shape[1] == 0:
        raise ValueError("Embedding shape does not match record count")
    if not np.isfinite(array).all():
        raise ValueError("Embeddings must be finite")
    norms = np.linalg.norm(array, axis=1, keepdims=True)
    if (norms == 0).any():
        raise ValueError("Zero embeddings cannot be used for cosine similarity")
    return array / norms


def rank_safe_candidates(
    query,
    worries,
    quotes,
    links,
    quote_ids,
    quote_metadata,
    worry_similarities,
    case_similarities,
    config,
):
    """Apply the shared safe-link candidate union and legacy score rules."""
    nearest = np.argsort(-worry_similarities, kind="stable")[:config.candidate_worries]
    candidates = {}
    for index in nearest:
        for quote_id in links[index]:
            candidates.setdefault(quote_id, []).append(int(index))
    query_meta = metadata(query)
    matches = []
    for index, quote_id in enumerate(quote_ids):
        if quote_id not in candidates:
            continue
        sources = candidates[quote_id]
        meta = quote_metadata[index]
        common = {
            field: sorted(query_meta[field] & meta[field])
            for field in ("situation", "emotion", "behavior")
        }
        common["solution"] = sorted(
            matching_solutions(query_meta["solution"], meta["solution"])
        )
        worry_sim = float(max(worry_similarities[i] for i in sources))
        case_sim = float(case_similarities[index])
        scores = {
            "worry": worry_sim * config.worry_weight,
            "case": case_sim * config.case_weight,
            "vote": (len(sources) - 1) * config.vote_bonus,
            "behavior": bool(common["behavior"]) * config.behavior_bonus,
            "situation": len(common["situation"]) * config.situation_bonus,
            "emotion": len(common["emotion"]) * config.emotion_bonus,
            "solution": bool(common["solution"]) * config.solution_bonus,
        }
        matches.append({
            "quote_id": quote_id,
            "quote": quotes[index]["quote"],
            "final_score": sum(scores.values()),
            "components": scores,
            "worry_similarity": worry_sim,
            "case_similarity": case_sim,
            "vote_count": len(sources),
            "source_worry_indices": sources,
            "matched_labels": common,
        })
    matches.sort(key=lambda row: (-row["final_score"], row["quote_id"]))
    return matches[:config.top_k], len(matches), nearest


class HybridRetriever:
    """Encode corpus once; restrict all recommendations to linked safe IDs.

    encoder follows SentenceTransformer.encode(list[str]) and can be injected
    for offline tests. No model is loaded or downloaded on import.
    """

    def __init__(self, worries, quotes, encoder, config=None):
        self.config = config or RerankConfig()
        self.encoder = encoder
        self.worries = list(worries)
        self.quotes = list(quotes)
        if not self.worries or not self.quotes:
            raise ValueError("Worry and Quote corpora must both be nonempty")
        self.quote_ids = [identifier(row.get("quote_id")) for row in self.quotes]
        if len(set(self.quote_ids)) != len(self.quote_ids):
            raise ValueError("Duplicate quote_id after normalization")
        self.links = [safe_ids(row) for row in self.worries]
        unknown = set().union(*self.links) - set(self.quote_ids)
        if unknown:
            raise ValueError(f"safe_quote_ids reference missing Quotes: {sorted(unknown)}")
        worry_texts = [text(row.get("worry")) for row in self.worries]
        quote_cases = [context(row) for row in self.quotes]
        if not all(worry_texts) or not all(quote_cases):
            raise ValueError("DB Worry text and Quote case/summary must be nonempty")
        if not all(text(row.get("quote")) for row in self.quotes):
            raise ValueError("Quote text must be nonempty")
        self.quote_metadata = [metadata(row) for row in self.quotes]
        self.worry_vectors = normalized(encoder.encode(worry_texts), len(worry_texts))
        self.case_vectors = normalized(encoder.encode(quote_cases), len(quote_cases))
        if self.worry_vectors.shape[1] != self.case_vectors.shape[1]:
            raise ValueError("Worry and Quote embedding dimensions differ")

    def search(self, query):
        worry, case = text(query.get("worry")), context(query)
        if not worry or not case:
            raise ValueError("Query requires worry and case/summary")
        vectors = normalized(self.encoder.encode([worry, case]), 2)
        if vectors.shape[1] != self.worry_vectors.shape[1]:
            raise ValueError("Query and corpus embedding dimensions differ")
        similarities = np.clip(self.worry_vectors @ vectors[0], -1, 1)
        case_similarities = np.clip(self.case_vectors @ vectors[1], -1, 1)
        matches, candidate_count, _ = rank_safe_candidates(
            query, self.worries, self.quotes, self.links, self.quote_ids,
            self.quote_metadata, similarities, case_similarities, self.config,
        )
        return {"worry": worry, "case": case, "config": asdict(self.config),
                "candidate_count": candidate_count, "top_matches": matches}
