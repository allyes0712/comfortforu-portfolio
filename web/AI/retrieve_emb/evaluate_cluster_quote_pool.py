"""Measure how many known-safe Quote links survive cluster-shared top-50 pools."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.records import context, metadata
from retrieve_emb.cluster_worries import (
    DEFAULT_CANDIDATES,
    DEFAULT_JUDGE,
    DEFAULT_OUTPUT,
    DEFAULT_QUOTES,
    DEFAULT_WORRIES,
    read_jsonl,
    write_json,
)
from retrieve_emb.embedding_cache import embedding_cache_path, load_embeddings


def top_quote_indices(scores: np.ndarray, quote_ids: list[str], limit: int) -> list[int]:
    if not 1 <= limit <= len(quote_ids):
        raise ValueError("Quote pool size must be between 1 and the Quote count")
    return sorted(
        range(len(quote_ids)), key=lambda index: (-float(scores[index]), int(quote_ids[index]))
    )[:limit]


def retention(
    known_by_worry: dict[str, set[str]],
    candidate_ids_by_worry: dict[str, set[str]],
) -> dict:
    known_pairs = sum(map(len, known_by_worry.values()))
    retained_pairs = sum(
        len(quote_ids & candidate_ids_by_worry.get(sample_id, set()))
        for sample_id, quote_ids in known_by_worry.items()
    )
    covered_worries = sum(
        bool(quote_ids & candidate_ids_by_worry.get(sample_id, set()))
        for sample_id, quote_ids in known_by_worry.items()
    )
    return {
        "known_pairs": known_pairs,
        "retained_pairs": retained_pairs,
        "pair_recall": retained_pairs / known_pairs if known_pairs else 0.0,
        "worries_with_known_links": len(known_by_worry),
        "worries_with_any_retained_link": covered_worries,
        "worry_recall": covered_worries / len(known_by_worry) if known_by_worry else 0.0,
    }


def evaluate(
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    judge_dir: Path = DEFAULT_JUDGE,
    cluster_dir: Path = DEFAULT_OUTPUT,
    pool_size: int = 50,
    model: str = "qwen3-embedding:8b",
    cluster_counts: tuple[int, ...] = (50, 100),
) -> dict:
    worries, quotes = read_jsonl(worries_path), read_jsonl(quotes_path)
    worry_by_id = {str(row["sample_id"]): row for row in worries}
    quote_ids = [str(row["quote_id"]) for row in quotes]
    if len(worry_by_id) != len(worries) or len(set(quote_ids)) != len(quotes):
        raise ValueError("Worry and Quote IDs must be unique")
    worry_cases, quote_cases = [context(row) for row in worries], [context(row) for row in quotes]
    texts = list(dict.fromkeys(worry_cases + quote_cases))
    cache_path = embedding_cache_path(DEFAULT_CANDIDATES / "embeddings", model, texts)
    matrix = load_embeddings(cache_path, model, texts)
    positions = {value: index for index, value in enumerate(texts)}
    worry_vectors = matrix[[positions[value] for value in worry_cases]]
    quote_vectors = matrix[[positions[value] for value in quote_cases]]
    quote_situations = [metadata(row)["situation"] for row in quotes]
    worry_situations = [metadata(row)["situation"] for row in worries]
    approved_rows = read_jsonl(judge_dir / "approved_pairs.jsonl")
    known_by_worry: dict[str, set[str]] = defaultdict(set)
    for row in approved_rows:
        sample_id, quote_id = str(row["sample_id"]), str(row["quote_id"])
        if sample_id not in worry_by_id or quote_id not in quote_ids:
            raise ValueError(f"Unknown approved pair: {sample_id}, {quote_id}")
        known_by_worry[sample_id].add(quote_id)
    worry_positions = {str(row["sample_id"]): index for index, row in enumerate(worries)}
    print(f"Loaded {len(worries):,} Worries, {len(quotes)} Quotes, {len(approved_rows):,} approved pairs", flush=True)

    results = {}
    with threadpool_limits(limits=4):
        for count in cluster_counts:
            assignments = read_jsonl(cluster_dir / f"assignments_k{count}.jsonl")
            cluster_by_worry = {str(row["sample_id"]): int(row["cluster_id"]) for row in assignments}
            if set(cluster_by_worry) != set(worry_by_id) or len(assignments) != len(worries):
                raise ValueError(f"Cluster assignments do not match Worry IDs: k={count}")
            indices_by_cluster: dict[int, list[int]] = defaultdict(list)
            for sample_id, cluster_id in cluster_by_worry.items():
                indices_by_cluster[cluster_id].append(worry_positions[sample_id])

            pools: dict[int, dict] = {}
            for cluster_id, indices in sorted(indices_by_cluster.items()):
                centroid = normalize(worry_vectors[indices].mean(axis=0, keepdims=True))[0]
                cosine = quote_vectors @ centroid
                situation_counts = Counter(
                    label for index in indices for label in worry_situations[index]
                )
                expected_bonus = np.asarray([
                    0.1 * sum(situation_counts[label] / len(indices) for label in labels)
                    for labels in quote_situations
                ])
                pools[cluster_id] = {
                    "size": len(indices),
                    "cosine": [quote_ids[index] for index in top_quote_indices(cosine, quote_ids, pool_size)],
                    "cosine_situation": [
                        quote_ids[index] for index in top_quote_indices(
                            cosine + expected_bonus, quote_ids, pool_size
                        )
                    ],
                }

            result = {}
            for method in ("cosine", "cosine_situation"):
                by_worry = {
                    sample_id: set(pools[cluster_id][method])
                    for sample_id, cluster_id in cluster_by_worry.items()
                    if sample_id in known_by_worry
                }
                metrics = retention(known_by_worry, by_worry)
                per_cluster = []
                for cluster_id, indices in sorted(indices_by_cluster.items()):
                    known = {
                        str(worries[index]["sample_id"]): known_by_worry[str(worries[index]["sample_id"])]
                        for index in indices if str(worries[index]["sample_id"]) in known_by_worry
                    }
                    candidate_set = set(pools[cluster_id][method])
                    item = retention(known, {sample_id: candidate_set for sample_id in known})
                    per_cluster.append({"cluster_id": cluster_id, "size": len(indices), **item})
                result[method] = {**metrics, "per_cluster": per_cluster}
                print(
                    f"k={count} {method}: pair_recall={metrics['pair_recall']:.3f}, "
                    f"worry_recall={metrics['worry_recall']:.3f}", flush=True,
                )
            results[str(count)] = result
            write_json(cluster_dir / f"quote_pools_k{count}_top{pool_size}.json", pools)

        direct_pools = {}
        for sample_id in known_by_worry:
            index = worry_positions[sample_id]
            cosine = quote_vectors @ worry_vectors[index]
            bonus = np.asarray([
                0.1 * len(worry_situations[index] & quote_labels)
                for quote_labels in quote_situations
            ])
            direct_pools[sample_id] = set(
                quote_ids[position] for position in top_quote_indices(
                    cosine + bonus, quote_ids, pool_size
                )
            )
        direct = retention(known_by_worry, direct_pools)
        print(
            f"direct per-Worry cosine+situation: pair_recall={direct['pair_recall']:.3f}, "
            f"worry_recall={direct['worry_recall']:.3f}", flush=True,
        )

    report = {
        "model": model,
        "cache": str(cache_path),
        "judge_run": judge_dir.name,
        "pool_size": pool_size,
        "worry_count": len(worries),
        "quote_count": len(quotes),
        "full_judge_pair_count": len(worries) * pool_size,
        "known_approved_pair_count": len(approved_rows),
        "cluster_results": results,
        "direct_worry_top50": direct,
    }
    write_json(cluster_dir / f"quote_pool_evaluation_top{pool_size}.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worries", type=Path, default=DEFAULT_WORRIES)
    parser.add_argument("--quotes", type=Path, default=DEFAULT_QUOTES)
    parser.add_argument("--judge-dir", type=Path, default=DEFAULT_JUDGE)
    parser.add_argument("--cluster-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--pool-size", type=int, default=50)
    parser.add_argument("--model", default="qwen3-embedding:8b")
    parser.add_argument("--clusters", type=int, nargs="+", default=[50, 100])
    args = parser.parse_args()
    evaluate(
        args.worries, args.quotes, args.judge_dir, args.cluster_dir,
        args.pool_size, args.model, tuple(args.clusters),
    )
