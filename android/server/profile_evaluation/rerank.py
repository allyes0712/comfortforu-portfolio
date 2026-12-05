"""고정된 기기 임베딩에서 뽑은 후보 2명을 한국어 텍스트 쌍으로 재평가한다."""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

from server.mailbox import select_recipient
from .calibrate import metrics
from .evaluate import ROOT, read

MODEL_ID = "BAAI/bge-reranker-v2-m3"
REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
WEIGHTS_SHA256 = "d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286"
TOP_K = 2
BATCH_SIZE = 8


def score_pairs(baseline, model_dir):
    import torch
    import transformers
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    fixture = read("cases.json")
    text = {row[0]: row[-1] for row in fixture["queries"] + read("threshold_letters.json")}
    source = model_dir or MODEL_ID
    if model_dir:
        # 로컬 복사본을 쓸 때도 보고서에 기록할 공식 리비전의 가중치인지 확인한다.
        with (Path(model_dir) / "model.safetensors").open("rb") as weights:
            if hashlib.file_digest(weights, "sha256").hexdigest() != WEIGHTS_SHA256:
                raise ValueError("고정 리비전의 가중치 해시와 일치하지 않습니다.")
    options = {"local_files_only": True} if model_dir else {"revision": REVISION}
    tokenizer = AutoTokenizer.from_pretrained(source, **options)
    model = AutoModelForSequenceClassification.from_pretrained(source, use_safetensors=True, **options)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model.to(device).eval()

    # 기대 수신자와 데이터 분할은 추론에 넣지 않는다. 0.61 미만인 후보도 2위까지 포함한다.
    pairs, keys = [], []
    scores = {r["id"]: {} for r in baseline}
    for r in baseline:
        for owner in sorted(r["scores"], key=r["scores"].get, reverse=True)[:TOP_K]:
            scores[r["id"]][owner] = []
            for worry in fixture["profiles"][owner]:
                keys.append((r["id"], owner))
                pairs.append((text[r["id"]], worry))

    started = time.monotonic()
    with torch.inference_mode():
        for i in range(0, len(pairs), BATCH_SIZE):
            batch = tokenizer(pairs[i:i+BATCH_SIZE], padding=True, truncation=True, max_length=512,
                              return_tensors="pt").to(device)
            values = model(**batch).logits.view(-1).float().sigmoid().cpu().tolist()
            for (qid, owner), value in zip(keys[i:i+BATCH_SIZE], values, strict=True):
                if not math.isfinite(value):
                    raise ValueError(f"{qid}/{owner}: non-finite score")
                scores[qid][owner].append(value)
            if (i + BATCH_SIZE) % 200 == 0:
                print(f"{i+BATCH_SIZE}/{len(pairs)}", flush=True)
    runtime = dict(model=MODEL_ID, revision=REVISION, weights_sha256=WEIGHTS_SHA256, device=device, dtype=str(model.dtype),
                   torch=torch.__version__, transformers=transformers.__version__, pairs=len(pairs),
                   batch_size=BATCH_SIZE, top_k=TOP_K, inference_seconds=round(time.monotonic()-started, 2))
    return scores, runtime


def summarize(rows, cutoff):
    counts, f_half = metrics(rows, cutoff)
    positive = [r for r in rows if r["expected"] is not None]
    return dict(**counts, positives=len(positive),
                top1=sum(max(r["scores"], key=r["scores"].get) == r["expected"] for r in positive),
                f_half=round(float(f_half), 6))


def evaluate(reference, pair_scores):
    old = reference["letters"]
    # 한 후보의 점수는 최근 고민별 점수의 최댓값이다. 동점이면 원래 후보 순위를 유지한다.
    new = [dict(r, scores={k: max(values) for k, values in pair_scores[r["id"]].items()}) for r in old]
    calibration = [r for r in new if r["split"] == "calibration"]
    # 시그모이드 점수의 별도 전달 기준을 선정용 68통의 F0.5로 선택한다. 동점이면 높은 값을 쓴다.
    cutoff = max((i / 100 for i in range(101)), key=lambda t: (metrics(calibration, t)[1], t))
    summary = {}
    for label in ("calibration", "holdout", "all"):
        summary[label] = {}
        for method, data, threshold in (("baseline", old, reference["selected_threshold"]), ("reranker", new, cutoff)):
            subset = [r for r in data if label == "all" or r["split"] == label]
            summary[label][method] = summarize(subset, threshold)
    letters = []
    for r in new:
        first = next(iter(r["scores"]))
        letters.append(dict(id=r["id"], split=r["split"], expected=r["expected"],
                            baseline_first=first, baseline_selected=r["selected"],
                            reranked_first=max(r["scores"], key=r["scores"].get),
                            reranked_selected=select_recipient(r["scores"].items(), cutoff),
                            scores_by_worry=pair_scores[r["id"]]))
    return dict(baseline_threshold=reference["selected_threshold"], reranker_threshold=cutoff,
                summary=summary, letters=letters)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", help="공식 고정 리비전을 내려받은 로컬 경로")
    args = parser.parse_args()
    reference = read("threshold_results.json")
    pairs, runtime = score_pairs(reference["letters"], args.model_dir)
    result = dict(runtime=runtime, **evaluate(reference, pairs))
    (ROOT / "rerank_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))
