"""Compare a candidate EmbeddingGemma runtime against the built final index."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.embeddinggemma import ollama_embed
from retrieve.records import context, identifier, metadata, safe_ids, text
from retrieve.rerank import RerankConfig, rank_safe_candidates


DEFAULT_INDEX = AI_ROOT / "data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1"
DEFAULT_OUTPUT = AI_ROOT / "data/experiments/embedding_compatibility/android_q4_self_check.json"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def percentile_summary(values: np.ndarray) -> dict[str, float]:
    return {
        "mean": float(values.mean()),
        "min": float(values.min()),
        "p05": float(np.percentile(values, 5)),
        "p50": float(np.percentile(values, 50)),
        "p95": float(np.percentile(values, 95)),
        "max": float(values.max()),
    }


def row_cosines(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    if left.shape != right.shape:
        raise ValueError(f"Embedding shapes differ: {left.shape} != {right.shape}")
    return np.einsum("ij,ij->i", left, right)


def overlap(left: list[str] | np.ndarray, right: list[str] | np.ndarray, size: int) -> float:
    return len(set(left) & set(right)) / size


def compare(
    index_dir: Path = DEFAULT_INDEX,
    *,
    baseline_model: str = "embeddinggemma-android-q4:latest",
    candidate_model: str = "embeddinggemma-android-q4:latest",
    sample_size: int = 100,
    seed: int = 3407,
    output: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    index_dir = Path(index_dir)
    manifest = json.loads((index_dir / "manifest.json").read_text(encoding="utf-8-sig"))
    worries = read_jsonl(index_dir / "worries.jsonl")
    quotes = read_jsonl(index_dir / "quotes.jsonl")
    worry_vectors = np.load(index_dir / "worry_embeddings.npy", mmap_mode="r")
    quote_vectors = np.load(index_dir / "quote_case_embeddings.npy", mmap_mode="r")
    if baseline_model != manifest.get("model"):
        raise ValueError("Baseline model must match the built index manifest")
    if not 1 <= sample_size <= len(worries):
        raise ValueError("sample_size is outside the Worry corpus")

    rng = np.random.default_rng(seed)
    sample_indices = np.sort(rng.choice(len(worries), size=sample_size, replace=False))
    sample_worries = [worries[int(index)] for index in sample_indices]
    raw_texts = [text(row.get("worry")) for row in sample_worries]
    case_texts = [context(row) for row in sample_worries]
    quote_cases = [context(row) for row in quotes]

    baseline_raw_queries = ollama_embed(raw_texts, model=baseline_model, role="query")
    candidate_raw_queries = ollama_embed(raw_texts, model=candidate_model, role="query")
    baseline_case_queries = ollama_embed(case_texts, model=baseline_model, role="query")
    candidate_case_queries = ollama_embed(case_texts, model=candidate_model, role="query")
    candidate_worry_documents = ollama_embed(raw_texts, model=candidate_model, role="document")
    candidate_quote_documents = ollama_embed(quote_cases, model=candidate_model, role="document")

    raw_query_cosines = row_cosines(baseline_raw_queries, candidate_raw_queries)
    case_query_cosines = row_cosines(baseline_case_queries, candidate_case_queries)
    worry_document_cosines = row_cosines(
        np.asarray(worry_vectors[sample_indices]), candidate_worry_documents,
    )
    quote_document_cosines = row_cosines(np.asarray(quote_vectors), candidate_quote_documents)

    links = [safe_ids(row) for row in worries]
    quote_ids = [identifier(row.get("quote_id")) for row in quotes]
    quote_metadata = [metadata(row) for row in quotes]
    config = RerankConfig(candidate_worries=50, top_k=5)
    top50_overlaps: list[float] = []
    top5_overlaps: list[float] = []
    exact_top5 = 0
    examples: list[dict[str, Any]] = []

    for position, query in enumerate(sample_worries):
        baseline_worry_scores = np.asarray(worry_vectors) @ baseline_raw_queries[position]
        candidate_worry_scores = np.asarray(worry_vectors) @ candidate_raw_queries[position]
        baseline_nearest = np.argsort(-baseline_worry_scores, kind="stable")[:50]
        candidate_nearest = np.argsort(-candidate_worry_scores, kind="stable")[:50]
        top50_overlaps.append(overlap(baseline_nearest, candidate_nearest, 50))

        baseline_case_scores = np.asarray(quote_vectors) @ baseline_case_queries[position]
        candidate_case_scores = np.asarray(quote_vectors) @ candidate_case_queries[position]
        baseline_matches, _, _ = rank_safe_candidates(
            query, worries, quotes, links, quote_ids, quote_metadata,
            baseline_worry_scores, baseline_case_scores, config,
        )
        candidate_matches, _, _ = rank_safe_candidates(
            query, worries, quotes, links, quote_ids, quote_metadata,
            candidate_worry_scores, candidate_case_scores, config,
        )
        baseline_ids = [row["quote_id"] for row in baseline_matches]
        candidate_ids = [row["quote_id"] for row in candidate_matches]
        top5_overlaps.append(overlap(baseline_ids, candidate_ids, 5))
        if baseline_ids == candidate_ids:
            exact_top5 += 1
        if len(examples) < 10 and baseline_ids != candidate_ids:
            examples.append({
                "sample_id": str(query["sample_id"]),
                "worry": query["worry"],
                "baseline_top5": baseline_ids,
                "candidate_top5": candidate_ids,
                "top50_overlap": top50_overlaps[-1],
                "top5_overlap": top5_overlaps[-1],
            })

    top50_values = np.asarray(top50_overlaps, dtype=np.float32)
    top5_values = np.asarray(top5_overlaps, dtype=np.float32)
    thresholds = {
        "paired_query_cosine_mean": 0.98,
        "top50_overlap_mean": 0.90,
        "top5_overlap_mean": 0.80,
    }
    metrics = {
        "raw_query_cosine": percentile_summary(raw_query_cosines),
        "case_query_cosine": percentile_summary(case_query_cosines),
        "worry_document_cosine": percentile_summary(worry_document_cosines),
        "quote_document_cosine": percentile_summary(quote_document_cosines),
        "top50_overlap": percentile_summary(top50_values),
        "top5_overlap": percentile_summary(top5_values),
        "exact_ordered_top5_rate": exact_top5 / sample_size,
    }
    passed = (
        min(metrics["raw_query_cosine"]["mean"], metrics["case_query_cosine"]["mean"])
        >= thresholds["paired_query_cosine_mean"]
        and metrics["top50_overlap"]["mean"] >= thresholds["top50_overlap_mean"]
        and metrics["top5_overlap"]["mean"] >= thresholds["top5_overlap_mean"]
    )
    result = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "index": str(index_dir.resolve()),
        "baseline_model": baseline_model,
        "candidate_model": candidate_model,
        "sample_size": sample_size,
        "seed": seed,
        "rerank_config": asdict(config),
        "thresholds": thresholds,
        "passed": passed,
        "metrics": metrics,
        "different_top5_examples": examples,
    }
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--baseline-model", default="embeddinggemma-android-q4:latest")
    parser.add_argument("--candidate-model", default="embeddinggemma-android-q4:latest")
    parser.add_argument("--sample-size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=3407)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    value = compare(
        args.index_dir,
        baseline_model=args.baseline_model,
        candidate_model=args.candidate_model,
        sample_size=args.sample_size,
        seed=args.seed,
        output=args.output,
    )
    print(json.dumps(value, ensure_ascii=False, indent=2))
