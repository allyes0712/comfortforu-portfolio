#!/usr/bin/env python3
"""Rejudge future worries with v5.2 emergence/recap calibration."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[1]
AI_ROOT = PIPELINE_ROOT.parent
sys.path[:0] = [str(PIPELINE_ROOT), str(PIPELINE_ROOT / "future_worry/context_composition_generation")]

from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator
from run_composition_generation_pilot import fill_prompt, prompt_hash, read_jsonl, write_jsonl

DIMS = ("context_a_relevance", "context_b_relevance", "persona_grounding", "trigger_connection", "emergence", "naturalness")
FLAGS = ("context_contradiction", "forced_connection", "unsupported_major_fact", "recap_failure", "generic_worry_failure")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--field", default="worry_quality_v5_2")
    p.add_argument("--model", default="gemma4:26b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def model(args):
    return OllamaTextGenerator({"name_or_path": args.model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})


def judge_identity(prompt_path, model_name, field):
    return f"future_worry_judge_v5_2:{prompt_hash(prompt_path)}:{model_name}:{field}"


def row_key(row, fallback=0):
    return str(row.get("sample_id") or row.get("event_id") or row.get("pair_id") or fallback)


def parse_quality(raw, event_type):
    x = extract_json_object(raw)
    if any(x.get(k) not in (0, 1, 2) for k in DIMS):
        raise ValueError("invalid v5.2 score")
    if any(not isinstance(x.get(k), bool) for k in FLAGS):
        raise ValueError("invalid v5.2 flag")
    overall = x["trigger_connection"] >= 1 and x["emergence"] >= 1 and x["naturalness"] >= 1 and (x["persona_grounding"] >= 1 or x["context_a_relevance"] >= 1 or x["context_b_relevance"] >= 1) and not any(x[k] for k in FLAGS)
    if event_type == "PERSONA_EVENT":
        high = overall and x["trigger_connection"] == 2 and x["emergence"] == 2 and x["naturalness"] == 2 and x["persona_grounding"] == 2 and not any(x[k] for k in FLAGS)
    else:
        high = overall and max(x["context_a_relevance"], x["context_b_relevance"]) == 2 and (x["context_a_relevance"] + x["context_b_relevance"]) >= 2 and x["trigger_connection"] == 2 and x["emergence"] == 2 and x["naturalness"] == 2 and not any(x[k] for k in FLAGS)
    inconsistency = []
    if x["emergence"] == 2 and x["recap_failure"]:
        inconsistency.append("emergence_2_with_recap_true")
    if x["emergence"] == 0 and not x["recap_failure"]:
        inconsistency.append("emergence_0_with_recap_false")
    return {
        **{k: x[k] for k in DIMS},
        **{k: x[k] for k in FLAGS},
        "overall_valid": overall,
        "high_quality_worry": high,
        "model_overall_valid": x.get("overall_valid"),
        "model_high_quality_worry": x.get("high_quality_worry"),
        "consistency_inconsistencies": inconsistency,
        "failure_reasons": x.get("failure_reasons", []),
        "reason": str(x.get("reason") or ""),
    }


def main():
    args = parse_args()
    prompt = HERE / "worry_judge_v5_2_prompt.md"
    jid = judge_identity(prompt, args.model, args.field)
    rows = read_jsonl(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cache = {}
    if args.resume and args.output.exists():
        for i, row in enumerate(read_jsonl(args.output)):
            q = row.get(args.field)
            if isinstance(q, dict) and q.get("judge_identity") == jid:
                cache[row_key(row, i)] = row
    if not args.resume:
        write_jsonl(args.output, [])
    gen = model(args)
    failed = []
    for i, row in enumerate(rows):
        key = row_key(row, i)
        if key in cache:
            continue
        q = fill_prompt(prompt, {"persona_summary": row.get("persona_summary") or "", "context_a": row.get("context_a") or "", "context_b": row.get("context_b") or "", "event_type": row.get("event_type") or "UNKNOWN", "trigger": row.get("trigger") or "", "current_worry": row.get("current_worry") or ""})
        try:
            quality = parse_quality(gen.generate(q, max_new_tokens=600, temperature=0, seed=args.seed + i), str(row.get("event_type") or "UNKNOWN"))
            quality["judge_model"] = args.model
            quality["judge_identity"] = jid
            out = dict(row)
            out[args.field] = quality
            with args.output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            cache[key] = out
            print(f"[V5.2 JUDGE {len(cache)}/{len(rows)}] {key}", flush=True)
        except Exception as e:
            failed.append({"sample_id": key, "error": repr(e)})
    final = [cache[row_key(row, i)] for i, row in enumerate(rows) if row_key(row, i) in cache]
    write_jsonl(args.output, final)
    if failed:
        write_jsonl(args.output.with_suffix(".failed.jsonl"), failed)
    q = [r.get(args.field, {}) for r in final]
    print(json.dumps({"N": len(final), "valid": sum(bool(x.get("overall_valid")) for x in q), "high_quality": sum(bool(x.get("high_quality_worry")) for x in q), "emergence": dict(Counter(x.get("emergence") for x in q)), "recap_failure": sum(bool(x.get("recap_failure")) for x in q), "inconsistency_count": sum(bool(x.get("consistency_inconsistencies")) for x in q), "failed": len(failed), "output": str(args.output), "field": args.field}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
