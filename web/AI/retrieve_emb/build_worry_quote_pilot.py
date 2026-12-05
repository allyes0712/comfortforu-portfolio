"""Build per-Worry top-50 Quote pairs from all Quotes for a stratified pilot."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import replace
import json
from pathlib import Path
import random
import sys

import numpy as np
from threadpoolctl import threadpool_limits

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.case_label_rerank import CaseLabelRerankConfig, score_case_label_pair
from retrieve.records import context, metadata
from retrieve_emb.cluster_worries import DEFAULT_CANDIDATES, DEFAULT_QUOTES, DEFAULT_WORRIES, read_jsonl
from retrieve_emb.embedding_cache import embedding_cache_path, load_embeddings

DEFAULT_OUTPUT = DEFAULT_CANDIDATES / "worry_quote_top50_pilot100/pairs.jsonl"


def quote_sort_key(value):
    value = str(value)
    try:
        return (0, int(value), value)
    except ValueError:
        return (1, 0, value)


def select_worries(worries: list[dict], count: int, seed: int) -> list[dict]:
    if not 1 <= count <= len(worries):
        raise ValueError("Pilot size must be between 1 and the Worry count")
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in worries:
        label = str(row.get("predicted_situation_primary") or "unknown")
        groups[label].append(row)
    randomizer = random.Random(seed)
    for rows in groups.values():
        randomizer.shuffle(rows)
    keys = sorted(groups)
    selected = []
    while len(selected) < count:
        for key in keys:
            if groups[key]:
                selected.append(groups[key].pop())
                if len(selected) == count:
                    break
    return selected


def rank_quotes_for_worry(
    worry: dict,
    quotes: list[dict],
    quote_vectors: np.ndarray,
    worry_vector: np.ndarray,
    top_k: int,
    config: CaseLabelRerankConfig,
) -> list[dict]:
    sample_id = str(worry["sample_id"])
    cosine = quote_vectors @ worry_vector
    scored = [
        (index, score_case_label_pair(worry, quote, float(cosine[index]), config))
        for index, quote in enumerate(quotes)
    ]
    scored.sort(key=lambda item: (
        -item[1]["final_score"], -item[1]["case_similarity"],
        quote_sort_key(quotes[item[0]]["quote_id"]),
    ))
    pairs = []
    worry_labels = {key: sorted(value) for key, value in metadata(worry).items()}
    for rank, (index, score) in enumerate(scored[:top_k], 1):
        quote = quotes[index]
        quote_id = str(quote["quote_id"])
        pairs.append({
            "pair_id": f"w{sample_id}-r{rank:02d}-q{quote_id}",
            "sample_id": sample_id, "rank": rank,
            "worry": worry["worry"], "summary": context(worry),
            "worry_labels": worry_labels,
            "quote_id": quote_id, "quote": quote["quote"],
            "quote_case": context(quote),
            "quote_labels": {key: sorted(value) for key, value in metadata(quote).items()},
            "quote_source_metadata": quote.get("source_metadata", {}),
            **score,
        })
    return pairs


def build(
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    output: Path = DEFAULT_OUTPUT,
    count: int = 100,
    top_k: int = 50,
    model: str = "qwen3-embedding:8b",
    seed: int = 3407,
) -> dict:
    worries, quotes = read_jsonl(worries_path), read_jsonl(quotes_path)
    if not 1 <= top_k <= len(quotes):
        raise ValueError("top_k must be between 1 and the Quote count")
    selected = select_worries(worries, count, seed)
    worry_cases = [context(row) for row in worries]
    quote_cases = [context(row) for row in quotes]
    texts = list(dict.fromkeys(worry_cases + quote_cases))
    cache = embedding_cache_path(DEFAULT_CANDIDATES / "embeddings", model, texts)
    matrix = load_embeddings(cache, model, texts)
    positions = {value: index for index, value in enumerate(texts)}
    quote_vectors = matrix[[positions[value] for value in quote_cases]]
    config = replace(CaseLabelRerankConfig(), top_k=top_k)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"Pilot input already exists: {output}")
    with threadpool_limits(limits=4), output.open("w", encoding="utf-8", newline="\n") as target:
        for worry in selected:
            worry_vector = matrix[positions[context(worry)]]
            for pair in rank_quotes_for_worry(
                worry, quotes, quote_vectors, worry_vector, top_k, config,
            ):
                target.write(json.dumps(pair, ensure_ascii=False) + "\n")
    return {
        "worry_count": len(selected), "quote_count": len(quotes),
        "pair_count": len(selected) * top_k, "top_k": top_k,
        "model": model, "seed": seed, "output": str(output),
        "sample_ids": [str(row["sample_id"]) for row in selected],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--top-k", type=int, default=50)
    args = parser.parse_args()
    print(json.dumps(build(output=args.output, count=args.count, top_k=args.top_k), ensure_ascii=False, indent=2))
