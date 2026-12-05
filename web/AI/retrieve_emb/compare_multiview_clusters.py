"""Compare summary-only and soft-label Worry clusters without calling Judge."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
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
    DEFAULT_CANDIDATES,
    DEFAULT_JUDGE,
    DEFAULT_QUOTES,
    DEFAULT_WORRIES,
    read_jsonl,
    write_json,
    write_jsonl,
)
from retrieve_emb.embedding_cache import embedding_cache_path, load_embeddings
from retrieve_emb.evaluate_cluster_quote_pool import retention, top_quote_indices


DEFAULT_OUTPUT = DEFAULT_CANDIDATES / "worry_clusters_multiview_n500_top50"
VARIANTS = {
    "summary": (0.0, 0.0),
    "situation_005": (0.05, 0.0),
    "situation_010": (0.10, 0.0),
    "situation_015": (0.15, 0.0),
    "situation_030": (0.30, 0.0),
    "situation_010_emotion_002": (0.10, 0.02),
    "situation_015_emotion_005": (0.15, 0.05),
    "situation_030_emotion_010": (0.30, 0.10),
}


def label_block(label_sets: list[set[str]]) -> np.ndarray:
    vocabulary = sorted(set().union(*label_sets))
    matrix = np.zeros((len(label_sets), len(vocabulary)), dtype=np.float32)
    positions = {label: index for index, label in enumerate(vocabulary)}
    for index, labels in enumerate(label_sets):
        for label in labels:
            matrix[index, positions[label]] = 1
    return normalize(matrix).astype(np.float32)


def combined_features(
    summary: np.ndarray,
    situation: np.ndarray,
    emotion: np.ndarray,
    situation_weight: float,
    emotion_weight: float,
) -> np.ndarray:
    if min(situation_weight, emotion_weight) < 0 or situation_weight + emotion_weight >= 1:
        raise ValueError("Label weights must be nonnegative and sum to less than 1")
    if not (len(summary) == len(situation) == len(emotion)):
        raise ValueError("Feature blocks must have the same row count")
    blocks = [summary * np.sqrt(1 - situation_weight - emotion_weight)]
    if situation_weight:
        blocks.append(situation * np.sqrt(situation_weight))
    if emotion_weight:
        blocks.append(emotion * np.sqrt(emotion_weight))
    return normalize(np.concatenate(blocks, axis=1)).astype(np.float32)


def cluster_quote_pool(
    labels: np.ndarray,
    worry_vectors: np.ndarray,
    quote_vectors: np.ndarray,
    worry_situations: list[set[str]],
    quote_situations: list[set[str]],
    quote_ids: list[str],
    limit: int,
) -> dict[int, list[str]]:
    pools = {}
    for cluster_id in sorted(set(map(int, labels))):
        indices = np.flatnonzero(labels == cluster_id)
        centroid = normalize(worry_vectors[indices].mean(axis=0, keepdims=True))[0]
        cosine = quote_vectors @ centroid
        counts = Counter(label for index in indices for label in worry_situations[index])
        expected_bonus = np.asarray([
            0.1 * sum(counts[label] / len(indices) for label in quote_labels)
            for quote_labels in quote_situations
        ])
        pools[cluster_id] = [
            quote_ids[index] for index in top_quote_indices(
                cosine + expected_bonus, quote_ids, limit
            )
        ]
    return pools


def primary_situation_purity(labels: np.ndarray, worries: list[dict]) -> float:
    by_cluster: dict[int, Counter] = defaultdict(Counter)
    for label, row in zip(labels, worries):
        by_cluster[int(label)][str(row.get("predicted_situation_primary") or "unknown")] += 1
    return sum(counts.most_common(1)[0][1] for counts in by_cluster.values()) / len(worries)


PAGE = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>라벨·Summary 군집 비교</title><style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:0;color:#203033;background:#f5f7f7}*{box-sizing:border-box}
body{margin:0;font-size:14px;line-height:1.5}header{background:#fff;border-bottom:1px solid #d7e0df}.wrap{max-width:1250px;margin:auto;padding:22px 24px}
h1{font-size:22px;margin:0 0 5px}p{margin:0;color:#596c70}.stats{display:flex;flex-wrap:wrap;gap:24px;margin-top:18px}.stats strong{font-size:18px;color:#203033}
main .wrap{padding-top:24px}.table-wrap{overflow-x:auto;background:#fff;border:1px solid #d7e0df;border-radius:5px}table{border-collapse:collapse;width:100%;min-width:940px}
th{text-align:left;background:#edf2f1;color:#445a5d;font-size:12px;padding:11px 12px}td{border-top:1px solid #e3e9e8;padding:11px 12px;vertical-align:top;font-variant-numeric:tabular-nums}
small{color:#607377}a{color:#176b5b}
@media(max-width:650px){.wrap{padding:16px}.stats{gap:10px 18px}}
</style></head><body><header><div class="wrap"><h1>라벨·Summary 군집 비교</h1><p>군집 공통 명언 50개 · 기존 Judge 승인 연결 보존율</p><div class="stats"><span><strong id="worries"></strong> 걱정</span><span><strong id="known"></strong> 기존 승인 쌍</span><span><strong id="quotes"></strong> 명언</span></div></div></header>
<main><div class="wrap"><div class="table-wrap"><table><thead><tr><th>군집 입력</th><th>군집 수</th><th>상황 가중치</th><th>감정 가중치</th><th>승인 쌍 보존</th><th>걱정별 연결 보존</th><th>Summary 응집도</th><th>상황 순도</th><th>군집 크기</th></tr></thead><tbody id="results"></tbody></table></div></div></main>
<script id="comparison-data" type="application/json">__DATA__</script><script>
const data=JSON.parse(document.querySelector('#comparison-data').textContent),$=id=>document.getElementById(id),fmt=new Intl.NumberFormat('ko-KR');
$('worries').textContent=fmt.format(data.worry_count);$('known').textContent=fmt.format(data.known_approved_pair_count);$('quotes').textContent=fmt.format(data.quote_count);
const rows=[...data.results].sort((a,b)=>b.pair_recall-a.pair_recall);
for(const item of rows){const tr=document.createElement('tr');for(const value of [item.variant,item.k,`${(item.situation_weight*100).toFixed(0)}%`,`${(item.emotion_weight*100).toFixed(0)}%`,`${fmt.format(item.retained_pairs)} / ${fmt.format(item.known_pairs)} (${(item.pair_recall*100).toFixed(1)}%)`,`${fmt.format(item.worries_with_any_retained_link)} / ${fmt.format(item.worries_with_known_links)} (${(item.worry_recall*100).toFixed(1)}%)`,item.summary_silhouette.toFixed(3),`${(item.primary_situation_purity*100).toFixed(1)}%`,`${item.min_cluster_size}–${item.max_cluster_size}`]){const td=document.createElement('td');td.textContent=value;tr.append(td)}$('results').append(tr)}
</script></body></html>'''


def compare(
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    judge_dir: Path = DEFAULT_JUDGE,
    output_dir: Path = DEFAULT_OUTPUT,
    model: str = "qwen3-embedding:8b",
    pool_size: int = 50,
    cluster_counts: tuple[int, ...] = (50, 100),
    components: int = 64,
    seed: int = 3407,
) -> dict:
    worries, quotes = read_jsonl(worries_path), read_jsonl(quotes_path)
    worry_ids = [str(row["sample_id"]) for row in worries]
    quote_ids = [str(row["quote_id"]) for row in quotes]
    if len(set(worry_ids)) != len(worries) or len(set(quote_ids)) != len(quotes):
        raise ValueError("Worry and Quote IDs must be unique")
    worry_cases, quote_cases = [context(row) for row in worries], [context(row) for row in quotes]
    texts = list(dict.fromkeys(worry_cases + quote_cases))
    cache_path = embedding_cache_path(DEFAULT_CANDIDATES / "embeddings", model, texts)
    matrix = load_embeddings(cache_path, model, texts)
    positions = {value: index for index, value in enumerate(texts)}
    worry_vectors = matrix[[positions[value] for value in worry_cases]]
    quote_vectors = matrix[[positions[value] for value in quote_cases]]
    worry_meta = [metadata(row) for row in worries]
    worry_situations = [item["situation"] for item in worry_meta]
    worry_emotions = [item["emotion"] for item in worry_meta]
    quote_situations = [metadata(row)["situation"] for row in quotes]
    known_by_worry: dict[str, set[str]] = defaultdict(set)
    approved_rows = read_jsonl(judge_dir / "approved_pairs.jsonl")
    for row in approved_rows:
        known_by_worry[str(row["sample_id"])].add(str(row["quote_id"]))
    if not set(known_by_worry) <= set(worry_ids):
        raise ValueError("Judge results contain unknown Worry IDs")

    print(f"Loaded {len(worries):,} Worries and {len(approved_rows):,} approved pairs", flush=True)
    with threadpool_limits(limits=4):
        summary = normalize(TruncatedSVD(
            n_components=components, n_iter=3, random_state=seed
        ).fit_transform(worry_vectors)).astype(np.float32)
        situation = label_block(worry_situations)
        emotion = label_block(worry_emotions)
        results = []
        for variant, (situation_weight, emotion_weight) in VARIANTS.items():
            features = combined_features(
                summary, situation, emotion, situation_weight, emotion_weight
            )
            for count in cluster_counts:
                clusterer = MiniBatchKMeans(
                    n_clusters=count, batch_size=1024, n_init=5,
                    max_iter=100, random_state=seed,
                )
                labels = clusterer.fit_predict(features)
                pools = cluster_quote_pool(
                    labels, worry_vectors, quote_vectors,
                    worry_situations, quote_situations, quote_ids, pool_size,
                )
                proposed = {
                    sample_id: set(pools[int(label)])
                    for sample_id, label in zip(worry_ids, labels)
                    if sample_id in known_by_worry
                }
                kept = retention(known_by_worry, proposed)
                sizes = Counter(map(int, labels))
                result = {
                    "variant": variant,
                    "k": count,
                    "situation_weight": situation_weight,
                    "emotion_weight": emotion_weight,
                    **kept,
                    "summary_silhouette": float(silhouette_score(
                        summary, labels, metric="cosine",
                        sample_size=min(1200, len(worries)), random_state=seed,
                    )),
                    "primary_situation_purity": primary_situation_purity(labels, worries),
                    "min_cluster_size": min(sizes.values()),
                    "max_cluster_size": max(sizes.values()),
                }
                results.append(result)
                write_jsonl(output_dir / f"assignments_{variant}_k{count}.jsonl", [
                    {"sample_id": sample_id, "cluster_id": int(label)}
                    for sample_id, label in zip(worry_ids, labels)
                ])
                write_json(output_dir / f"quote_pools_{variant}_k{count}.json", pools)
                print(
                    f"{variant} k={count}: pair={kept['pair_recall']:.3f}, "
                    f"worry={kept['worry_recall']:.3f}, "
                    f"summary_silhouette={result['summary_silhouette']:.3f}",
                    flush=True,
                )

    report = {
        "model": model,
        "cache": str(cache_path),
        "judge_run": judge_dir.name,
        "worry_count": len(worries),
        "quote_count": len(quotes),
        "known_approved_pair_count": len(approved_rows),
        "pool_size": pool_size,
        "components": components,
        "seed": seed,
        "results": results,
    }
    write_json(output_dir / "comparison.json", report)
    embedded = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    embedded = embedded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    (output_dir / "comparison.html").write_text(PAGE.replace("__DATA__", embedded), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worries", type=Path, default=DEFAULT_WORRIES)
    parser.add_argument("--quotes", type=Path, default=DEFAULT_QUOTES)
    parser.add_argument("--judge-dir", type=Path, default=DEFAULT_JUDGE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default="qwen3-embedding:8b")
    parser.add_argument("--pool-size", type=int, default=50)
    parser.add_argument("--clusters", type=int, nargs="+", default=[50, 100])
    args = parser.parse_args()
    compare(
        args.worries, args.quotes, args.judge_dir, args.output_dir,
        args.model, args.pool_size, tuple(args.clusters),
    )
