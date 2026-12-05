"""Compare masked-original clusters with existing summary cluster baselines."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from html import escape
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.cluster import MiniBatchKMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.records import context, metadata
from retrieve_emb.cluster_worries import (
    DEFAULT_CANDIDATES, DEFAULT_JUDGE, DEFAULT_QUOTES, DEFAULT_WORRIES,
    read_jsonl, write_json, write_jsonl,
)
from retrieve_emb.compare_multiview_clusters import (
    cluster_quote_pool, combined_features, label_block, primary_situation_purity,
)
from retrieve_emb.embedding_cache import embedding_cache_path, load_embeddings
from retrieve_emb.embed_masked_worries import MODEL, load_texts, text_digest
from retrieve_emb.evaluate_cluster_quote_pool import retention, top_quote_indices
from retrieve_emb.mask_worry_text import DEFAULT_OUTPUT


def render_comparison(report: dict, path: Path) -> None:
    rows = []
    for item in report["summary_baselines"] + report["results"]:
        name = item["variant"]
        rows.append(
            "<tr><th>" + escape(name) + "</th><td>" + str(item["k"]) + "</td><td>"
            + f"{item['retained_pairs']:,} / {item['known_pairs']:,} ({item['pair_recall']:.1%})"
            + "</td><td>" + f"{item['worry_recall']:.1%}" + "</td><td>"
            + f"{item['primary_situation_purity']:.1%}" + "</td></tr>"
        )
    page = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>가린 원문 군집 비교</title><style>*{box-sizing:border-box}body{margin:0;color:#253236;background:#f6f8f7;font:14px/1.5 system-ui,sans-serif;letter-spacing:0}
main{max-width:1100px;margin:auto;padding:28px 20px}h1{font-size:22px;margin:0 0 4px}p{color:#576a6b;margin:7px 0 20px}
table{border-collapse:collapse;width:100%;background:#fff}th,td{padding:11px 12px;border-bottom:1px solid #dce5e2;text-align:left;white-space:nowrap}
thead{background:#eaf1ef}.scroll{overflow-x:auto;border:1px solid #dce5e2}a{color:#176b59}</style><main>
<h1>가린 원문 군집 비교</h1><p>군집별 명언 후보 50개 · 기존 Judge 승인 쌍의 보존율</p>
<div class="scroll"><table><thead><tr><th>입력</th><th>군집</th><th>승인 쌍 보존</th><th>걱정별 보존</th><th>상황 순도</th></tr></thead><tbody>""" + "".join(rows) + """</tbody></table></div>
<p>승인 쌍은 기존 summary 후보에서만 Judge가 평가했으므로 새 후보의 품질 지표는 아닙니다.</p>
<p><a href="mask_audit.html">원문 마스킹 표본 보기</a></p></main></html>"""
    path.write_text(page, encoding="utf-8")


def load_raw_vectors(directory: Path, model: str, masked_rows: list[dict]) -> np.ndarray:
    texts = load_texts(directory / "masked_worries.jsonl")
    manifest = json.loads((directory / "raw_embeddings.json").read_text(encoding="utf-8"))
    if (manifest["model"] != model or manifest["digest"] != text_digest(texts, model)
            or manifest["count"] != len(texts) or manifest["completed"] != len(texts)):
        raise ValueError("Masked-original embedding cache is incomplete or mismatched")
    unique_vectors = np.load(directory / "raw_embeddings.npy", mmap_mode="r")
    if unique_vectors.shape != (len(texts), manifest["dimension"]):
        raise ValueError("Masked-original embedding shape mismatch")
    positions = {value: index for index, value in enumerate(texts)}
    return np.asarray(unique_vectors[[positions[row["masked_worry"]] for row in masked_rows]])


def compare(
    directory: Path = DEFAULT_OUTPUT,
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    judge_dir: Path = DEFAULT_JUDGE,
    model: str = MODEL,
    pool_size: int = 50,
    cluster_counts: tuple[int, ...] = (50, 100),
    seed: int = 3407,
) -> dict:
    worries, quotes = read_jsonl(worries_path), read_jsonl(quotes_path)
    masked_rows = read_jsonl(directory / "masked_worries.jsonl")
    worry_ids = [str(row["sample_id"]) for row in worries]
    quote_ids = [str(row["quote_id"]) for row in quotes]
    if (len(set(worry_ids)) != len(worries) or len(set(quote_ids)) != len(quotes)
            or worry_ids != [str(row["sample_id"]) for row in masked_rows]):
        raise ValueError("Input IDs are duplicated or masked rows are out of order")
    worry_vectors = load_raw_vectors(directory, model, masked_rows)
    quote_cases = [context(row) for row in quotes]
    texts = list(dict.fromkeys([context(row) for row in worries] + quote_cases))
    cache = embedding_cache_path(DEFAULT_CANDIDATES / "embeddings", model, texts)
    case_vectors = load_embeddings(cache, model, texts)
    positions = {value: index for index, value in enumerate(texts)}
    quote_vectors = normalize(case_vectors[[positions[value] for value in quote_cases]])
    worry_situations = [metadata(row)["situation"] for row in worries]
    quote_situations = [metadata(row)["situation"] for row in quotes]
    known_by_worry: dict[str, set[str]] = defaultdict(set)
    for row in read_jsonl(judge_dir / "approved_pairs.jsonl"):
        known_by_worry[str(row["sample_id"])].add(str(row["quote_id"]))
    if not set(known_by_worry) <= set(worry_ids):
        raise ValueError("Judge results contain unknown Worry IDs")

    with threadpool_limits(limits=4):
        reduced = normalize(TruncatedSVD(
            n_components=64, n_iter=3, random_state=seed,
        ).fit_transform(worry_vectors)).astype(np.float32)
        situation = label_block(worry_situations)
        results = []
        for variant, weight in (("masked_raw", 0.0), ("masked_raw_situation_010", 0.1)):
            features = combined_features(
                reduced, situation, situation, weight, 0.0,
            )
            for count in cluster_counts:
                labels = MiniBatchKMeans(
                    n_clusters=count, batch_size=1024, n_init=5,
                    max_iter=100, random_state=seed,
                ).fit_predict(features)
                pools = cluster_quote_pool(
                    labels, worry_vectors, quote_vectors, worry_situations,
                    quote_situations, quote_ids, pool_size,
                )
                proposed = {
                    sample_id: set(pools[int(label)])
                    for sample_id, label in zip(worry_ids, labels)
                    if sample_id in known_by_worry
                }
                kept = retention(known_by_worry, proposed)
                sizes = Counter(map(int, labels))
                result = {
                    "variant": variant, "k": count, "situation_weight": weight,
                    **kept,
                    "representation_silhouette": float(silhouette_score(
                        reduced, labels, metric="cosine",
                        sample_size=min(1200, len(worries)), random_state=seed,
                    )),
                    "primary_situation_purity": primary_situation_purity(labels, worries),
                    "min_cluster_size": min(sizes.values()),
                    "max_cluster_size": max(sizes.values()),
                }
                results.append(result)
                write_jsonl(directory / f"assignments_{variant}_k{count}.jsonl", [
                    {"sample_id": sample_id, "cluster_id": int(label)}
                    for sample_id, label in zip(worry_ids, labels)
                ])
                write_json(directory / f"quote_pools_{variant}_k{count}.json", pools)
                print(f"{variant} k={count}: pair={kept['pair_recall']:.3f}, worry={kept['worry_recall']:.3f}", flush=True)

        direct = {}
        worry_positions = {value: index for index, value in enumerate(worry_ids)}
        for sample_id in known_by_worry:
            index = worry_positions[sample_id]
            scores = quote_vectors @ worry_vectors[index]
            scores += np.asarray([
                0.1 * len(worry_situations[index] & labels)
                for labels in quote_situations
            ])
            direct[sample_id] = set(
                quote_ids[position] for position in top_quote_indices(scores, quote_ids, pool_size)
            )
        direct_metrics = retention(known_by_worry, direct)

    baseline_path = DEFAULT_CANDIDATES / "worry_clusters_multiview_n500_top50/comparison.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    baseline_results = [
        item for item in baseline["results"]
        if item["variant"] in ("summary", "situation_010") and item["k"] in cluster_counts
    ]
    report = {
        "model": model, "input": "masked original Worry text",
        "worry_count": len(worries), "quote_count": len(quotes),
        "known_approved_pair_count": sum(map(len, known_by_worry.values())),
        "pool_size": pool_size, "seed": seed, "results": results,
        "direct_masked_raw_top50": direct_metrics,
        "summary_baselines": baseline_results,
        "note": "Approved pairs were judged on previous summary-based candidates; recall is conditional on those known links. Silhouette values use different representations and should not be compared directly.",
    }
    write_json(directory / "comparison.json", report)
    render_comparison(report, directory / "comparison.html")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--pool-size", type=int, default=50)
    parser.add_argument("--clusters", type=int, nargs="+", default=[50, 100])
    args = parser.parse_args()
    compare(args.directory, pool_size=args.pool_size, cluster_counts=tuple(args.clusters))
