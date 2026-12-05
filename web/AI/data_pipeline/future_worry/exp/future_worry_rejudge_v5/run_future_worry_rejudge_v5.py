#!/usr/bin/env python3
"""Rejudge generated future worries with a relaxed v5 future-worry rubric."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[2]
AI_ROOT = PIPELINE_ROOT.parent
sys.path[:0] = [str(PIPELINE_ROOT), str(PIPELINE_ROOT / "future_worry/context_composition_generation")]

from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator
from run_composition_generation_pilot import atomic_text, fill_prompt, prompt_hash, read_jsonl, write_jsonl

DIMS = ("context_a_relevance", "context_b_relevance", "trigger_connection", "emergence", "naturalness")
FLAGS = ("context_contradiction", "forced_connection", "unsupported_major_fact", "recap_failure", "generic_worry_failure")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=AI_ROOT / "data/experiments/nemotron_future_event_generation_v4_15/final_samples.jsonl")
    p.add_argument("--output", type=Path, default=Path("results/future_worry_rejudged_v5.jsonl"))
    p.add_argument("--report", type=Path, default=Path("results/future_worry_rejudged_v5_report.md"))
    p.add_argument("--model", default="gemma4:26b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def model(args):
    return OllamaTextGenerator({"name_or_path": args.model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})


def identity(prompt_path, model_name):
    return f"future_worry_judge_v5:{prompt_hash(prompt_path)}:{model_name}"


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def parse_quality(raw):
    x = extract_json_object(raw)
    if any(x.get(k) not in (0, 1, 2) for k in DIMS):
        raise ValueError("invalid v5 score")
    if any(not isinstance(x.get(k), bool) for k in FLAGS):
        raise ValueError("invalid v5 flag")
    valid = x["trigger_connection"] >= 1 and x["emergence"] >= 1 and x["naturalness"] >= 1 and (x["context_a_relevance"] >= 1 or x["context_b_relevance"] >= 1) and not any(x[k] for k in FLAGS)
    high = x["trigger_connection"] == 2 and x["emergence"] == 2 and x["naturalness"] == 2 and max(x["context_a_relevance"], x["context_b_relevance"]) == 2 and min(x["context_a_relevance"], x["context_b_relevance"]) >= 1 and not any(x[k] for k in FLAGS)
    return {
        **{k: x[k] for k in DIMS},
        **{k: x[k] for k in FLAGS},
        "overall_valid": valid,
        "high_quality_worry": high,
        "model_overall_valid": x.get("overall_valid"),
        "model_high_quality_worry": x.get("high_quality_worry"),
        "failure_reasons": x.get("failure_reasons", []),
        "reason": str(x.get("reason") or ""),
    }


def row_key(row, fallback):
    return str(row.get("sample_id") or row.get("event_id") or row.get("pair_id") or fallback)


def old_quality(row):
    q = row.get("worry_quality")
    return q if isinstance(q, dict) else {}


def rejudge(args):
    prompt = HERE / "worry_judge_v5_prompt.md"
    judge_id = identity(prompt, args.model)
    rows = read_jsonl(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cache = {}
    if args.resume and args.output.exists():
        for i, row in enumerate(read_jsonl(args.output)):
            q = row.get("worry_quality_v5")
            if isinstance(q, dict) and q.get("judge_identity") == judge_id:
                cache[row_key(row, i)] = row
    if not args.resume:
        write_jsonl(args.output, [])
    gen = model(args)
    failed = []
    for i, row in enumerate(rows):
        key = row_key(row, i)
        if key in cache:
            continue
        missing = [k for k in ("context_a", "context_b", "trigger", "current_worry") if not row.get(k)]
        if missing:
            out = dict(row)
            out["worry_quality_v5"] = {"judge_identity": judge_id, "error": f"missing fields: {missing}"}
            with args.output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            cache[key] = out
            failed.append({"key": key, "error": out["worry_quality_v5"]["error"]})
            continue
        q = fill_prompt(prompt, {"context_a": row["context_a"], "context_b": row["context_b"], "trigger": row["trigger"], "current_worry": row["current_worry"]})
        try:
            quality = parse_quality(gen.generate(q, max_new_tokens=400, temperature=0, seed=args.seed + i))
            quality["judge_model"] = args.model
            quality["judge_identity"] = judge_id
            out = dict(row)
            out["worry_quality_v5"] = quality
            with args.output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            cache[key] = out
            print(f"[V5 JUDGE {len(cache)}/{len(rows)}] {key}", flush=True)
        except Exception as e:
            failed.append({"key": key, "error": repr(e)})
    final = [cache[row_key(row, i)] for i, row in enumerate(rows) if row_key(row, i) in cache]
    write_jsonl(args.output, final)
    write_report(args.report, final, failed, args.input, args.output, prompt)
    return final, failed


def confusion(rows, old_key, new_key):
    c = Counter()
    for row in rows:
        old = bool(old_quality(row).get(old_key))
        new = bool(row.get("worry_quality_v5", {}).get(new_key))
        c[(old, new)] += 1
    return c


def score_distribution(rows, key):
    c = Counter(row["worry_quality_v5"].get(key) for row in rows if isinstance(row.get("worry_quality_v5"), dict) and "error" not in row["worry_quality_v5"])
    return {0: c.get(0, 0), 1: c.get(1, 0), 2: c.get(2, 0)}


def utilization(row):
    q = row["worry_quality_v5"]
    a, b = q["context_a_relevance"], q["context_b_relevance"]
    if a == 2 and b == 2:
        return "A2/B2"
    if a == 2 and b == 1:
        return "A2/B1"
    if a == 1 and b == 2:
        return "A1/B2"
    if a == 1 and b == 1:
        return "A1/B1"
    if (a >= 1 and b == 0) or (b >= 1 and a == 0):
        return "one-memory only"
    return "neither"


def example_lines(rows, title, predicate, limit=10):
    lines = [f"### {title}", ""]
    xs = [r for r in rows if predicate(r)][:limit]
    if not xs:
        lines.append("- None.")
    for row in xs:
        q = row["worry_quality_v5"]
        lines.append(f"- `{row_key(row, 0)}` event_type={row.get('event_type')} A={q.get('context_a_relevance')} B={q.get('context_b_relevance')} old_valid={old_quality(row).get('overall_valid')} v5_valid={q.get('overall_valid')} old_high={old_quality(row).get('high_quality_worry')} v5_high={q.get('high_quality_worry')}")
        lines.append(f"  - Trigger: {row.get('trigger')}")
        lines.append(f"  - C: {row.get('current_worry')}")
        lines.append(f"  - Reason: {q.get('reason')}")
    lines.append("")
    return lines


def write_report(path, rows, failed, input_path, output_path, prompt_path):
    judged = [r for r in rows if isinstance(r.get("worry_quality_v5"), dict) and "error" not in r["worry_quality_v5"]]
    n = len(judged)
    by_type = defaultdict(list)
    for row in judged:
        by_type[str(row.get("event_type") or "UNKNOWN")].append(row)
    lines = [
        "# Future Worry Rejudge v5",
        "",
        f"- Input: `{input_path}`",
        f"- Output: `{output_path}`",
        f"- Prompt: `{prompt_path}`",
        f"- Judged rows: {n}",
        f"- Failed rows: {len(failed)}",
        "",
        "## Overall",
        "",
        f"- overall_valid rate: {mean(r['worry_quality_v5']['overall_valid'] for r in judged)}",
        f"- high_quality_worry rate: {mean(r['worry_quality_v5']['high_quality_worry'] for r in judged)}",
        "",
        "## Score distribution",
        "",
        "| score | context_a | context_b | trigger_connection | emergence | naturalness |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    dists = {k: score_distribution(judged, k) for k in DIMS}
    for score in (0, 1, 2):
        lines.append("| " + str(score) + " | " + " | ".join(str(dists[k][score]) for k in DIMS) + " |")
    lines += ["", "## Failure rate", "", "| failure | rate | count |", "|---|---:|---:|"]
    for flag in FLAGS:
        count = sum(r["worry_quality_v5"][flag] for r in judged)
        lines.append(f"| {flag} | {mean(r['worry_quality_v5'][flag] for r in judged)} | {count} |")
    lines += ["", "## Event type comparison", "", "| event_type | N | overall_valid | high_quality | A mean | B mean | trigger mean | emergence mean | naturalness mean |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for event_type, group in sorted(by_type.items()):
        lines.append(f"| {event_type} | {len(group)} | {mean(r['worry_quality_v5']['overall_valid'] for r in group)} | {mean(r['worry_quality_v5']['high_quality_worry'] for r in group)} | {mean(r['worry_quality_v5']['context_a_relevance'] for r in group)} | {mean(r['worry_quality_v5']['context_b_relevance'] for r in group)} | {mean(r['worry_quality_v5']['trigger_connection'] for r in group)} | {mean(r['worry_quality_v5']['emergence'] for r in group)} | {mean(r['worry_quality_v5']['naturalness'] for r in group)} |")
    util = Counter(utilization(r) for r in judged)
    lines += ["", "## Utilization", "", "| bucket | count | rate |", "|---|---:|---:|"]
    for key in ("A2/B2", "A2/B1", "A1/B2", "A1/B1", "one-memory only", "neither"):
        lines.append(f"| {key} | {util.get(key, 0)} | {mean([utilization(r) == key for r in judged])} |")
    cm_valid = confusion(judged, "overall_valid", "overall_valid")
    cm_high = confusion(judged, "high_quality_worry", "high_quality_worry")
    lines += [
        "",
        "## Confusion: old overall_valid vs v5 overall_valid",
        "",
        f"- old=false, v5=false: {cm_valid[(False, False)]}",
        f"- old=false, v5=true: {cm_valid[(False, True)]}",
        f"- old=true, v5=false: {cm_valid[(True, False)]}",
        f"- old=true, v5=true: {cm_valid[(True, True)]}",
        "",
        "## Confusion: old high_quality_worry vs v5 high_quality_worry",
        "",
        f"- old=false, v5=false: {cm_high[(False, False)]}",
        f"- old=false, v5=true: {cm_high[(False, True)]}",
        f"- old=true, v5=false: {cm_high[(True, False)]}",
        f"- old=true, v5=true: {cm_high[(True, True)]}",
        "",
    ]
    lines += example_lines(judged, "valid -> invalid", lambda r: old_quality(r).get("overall_valid") and not r["worry_quality_v5"]["overall_valid"])
    lines += example_lines(judged, "invalid -> valid", lambda r: not old_quality(r).get("overall_valid") and r["worry_quality_v5"]["overall_valid"])
    lines += example_lines(judged, "high_quality -> non-high-quality", lambda r: old_quality(r).get("high_quality_worry") and not r["worry_quality_v5"]["high_quality_worry"])
    lines += example_lines(judged, "A. valid but one memory relevance is 0", lambda r: r["worry_quality_v5"]["overall_valid"] and ((r["worry_quality_v5"]["context_a_relevance"] == 0) ^ (r["worry_quality_v5"]["context_b_relevance"] == 0)))
    lines += example_lines(judged, "B. both contexts relevant but forced_connection=true", lambda r: r["worry_quality_v5"]["context_a_relevance"] >= 1 and r["worry_quality_v5"]["context_b_relevance"] >= 1 and r["worry_quality_v5"]["forced_connection"])
    lines += example_lines(judged, "C. old relevance >=1 but v5 lowered to 0", lambda r: old_quality(r).get("context_a_relevance", 0) >= 1 and r["worry_quality_v5"]["context_a_relevance"] == 0 or old_quality(r).get("context_b_relevance", 0) >= 1 and r["worry_quality_v5"]["context_b_relevance"] == 0)
    lines += example_lines(judged, "D. PERSONA_EVENT neither memory but valid/high", lambda r: r.get("event_type") == "PERSONA_EVENT" and r["worry_quality_v5"]["context_a_relevance"] == 0 and r["worry_quality_v5"]["context_b_relevance"] == 0 and (r["worry_quality_v5"]["overall_valid"] or r["worry_quality_v5"]["high_quality_worry"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(path, "\n".join(lines) + "\n")


def main():
    args = parse_args()
    rows, failed = rejudge(args)
    judged = [r for r in rows if isinstance(r.get("worry_quality_v5"), dict) and "error" not in r["worry_quality_v5"]]
    summary = {
        "N": len(judged),
        "overall_valid_rate": mean(r["worry_quality_v5"]["overall_valid"] for r in judged),
        "high_quality_worry_rate": mean(r["worry_quality_v5"]["high_quality_worry"] for r in judged),
        "score_distribution": {k: score_distribution(judged, k) for k in DIMS},
        "failure_rate": {k: mean(r["worry_quality_v5"][k] for r in judged) for k in FLAGS},
        "failed": len(failed),
        "output": str(args.output),
        "report": str(args.report),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
