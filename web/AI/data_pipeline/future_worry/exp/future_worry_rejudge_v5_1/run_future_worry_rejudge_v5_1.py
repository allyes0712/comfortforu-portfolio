#!/usr/bin/env python3
"""Rejudge future worries with v5.1 while preserving v5 fields."""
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

DIMS = ("context_a_relevance", "context_b_relevance", "persona_grounding", "trigger_connection", "emergence", "naturalness")
FLAGS = ("context_contradiction", "forced_connection", "unsupported_major_fact", "recap_failure", "generic_worry_failure")
EVENT_TYPES = ("MEMORY_CONTINUATION", "PERSONA_EVENT")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=Path("results/future_worry_rejudged_v5.jsonl"))
    p.add_argument("--output", type=Path, default=Path("results/future_worry_rejudged_v5_1.jsonl"))
    p.add_argument("--report", type=Path, default=Path("results/future_worry_rejudged_v5_1_report.md"))
    p.add_argument("--changed-cases", type=Path, default=Path("results/future_worry_rejudged_v5_1_changed_cases.jsonl"))
    p.add_argument("--review-cases", type=Path, default=Path("results/future_worry_rejudged_v5_1_review_cases.jsonl"))
    p.add_argument("--model", default="gemma4:26b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def model(args):
    return OllamaTextGenerator({"name_or_path": args.model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})


def identity(prompt_path, model_name):
    return f"future_worry_judge_v5_1:{prompt_hash(prompt_path)}:{model_name}"


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def q5(row):
    q = row.get("worry_quality_v5")
    return q if isinstance(q, dict) else {}


def q51(row):
    q = row.get("worry_quality_v5_1")
    return q if isinstance(q, dict) else {}


def row_key(row, fallback):
    return str(row.get("sample_id") or row.get("event_id") or row.get("pair_id") or fallback)


def parse_quality(raw, event_type):
    x = extract_json_object(raw)
    if any(x.get(k) not in (0, 1, 2) for k in DIMS):
        raise ValueError("invalid v5.1 score")
    if any(not isinstance(x.get(k), bool) for k in FLAGS):
        raise ValueError("invalid v5.1 flag")
    overall = x["trigger_connection"] >= 1 and x["emergence"] >= 1 and x["naturalness"] >= 1 and (x["persona_grounding"] >= 1 or x["context_a_relevance"] >= 1 or x["context_b_relevance"] >= 1) and not any(x[k] for k in FLAGS)
    if event_type == "PERSONA_EVENT":
        high = overall and x["trigger_connection"] == 2 and x["emergence"] == 2 and x["naturalness"] == 2 and x["persona_grounding"] == 2 and not any(x[k] for k in FLAGS)
    else:
        high = overall and max(x["context_a_relevance"], x["context_b_relevance"]) == 2 and (x["context_a_relevance"] + x["context_b_relevance"]) >= 2 and x["trigger_connection"] == 2 and x["emergence"] == 2 and x["naturalness"] == 2 and not any(x[k] for k in FLAGS)
    return {
        **{k: x[k] for k in DIMS},
        **{k: x[k] for k in FLAGS},
        "overall_valid": overall,
        "high_quality_worry": high,
        "model_overall_valid": x.get("overall_valid"),
        "model_high_quality_worry": x.get("high_quality_worry"),
        "failure_reasons": x.get("failure_reasons", []),
        "reason": str(x.get("reason") or ""),
    }


def rejudge(args):
    prompt = HERE / "worry_judge_v5_1_prompt.md"
    judge_id = identity(prompt, args.model)
    rows = read_jsonl(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cache = {}
    if args.resume and args.output.exists():
        for i, row in enumerate(read_jsonl(args.output)):
            q = row.get("worry_quality_v5_1")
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
        missing = [k for k in ("persona_summary", "context_a", "context_b", "trigger", "current_worry") if not row.get(k)]
        if missing:
            out = dict(row)
            out["worry_quality_v5_1"] = {"judge_identity": judge_id, "error": f"missing fields: {missing}"}
            with args.output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            cache[key] = out
            failed.append({"key": key, "error": out["worry_quality_v5_1"]["error"]})
            continue
        q = fill_prompt(prompt, {"persona_summary": row["persona_summary"], "context_a": row["context_a"], "context_b": row["context_b"], "event_type": row.get("event_type") or "UNKNOWN", "trigger": row["trigger"], "current_worry": row["current_worry"]})
        try:
            quality = parse_quality(gen.generate(q, max_new_tokens=500, temperature=0, seed=args.seed + i), str(row.get("event_type") or "UNKNOWN"))
            quality["judge_model"] = args.model
            quality["judge_identity"] = judge_id
            out = dict(row)
            out["worry_quality_v5_1"] = quality
            with args.output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            cache[key] = out
            print(f"[V5.1 JUDGE {len(cache)}/{len(rows)}] {key}", flush=True)
        except Exception as e:
            failed.append({"key": key, "error": repr(e)})
    final = [cache[row_key(row, i)] for i, row in enumerate(rows) if row_key(row, i) in cache]
    write_jsonl(args.output, final)
    changed = changed_cases(final)
    write_jsonl(args.changed_cases, changed)
    review = review_cases(final)
    write_jsonl(args.review_cases, review)
    write_report(args.report, final, changed, review, failed, args.input, args.output, args.changed_cases, args.review_cases, prompt)
    return final, changed, failed


def transition(rows, metric):
    c = Counter((bool(q5(r).get(metric)), bool(q51(r).get(metric))) for r in rows)
    return {"true_true": c[(True, True)], "true_false": c[(True, False)], "false_true": c[(False, True)], "false_false": c[(False, False)]}


def failure_counts(rows):
    return {flag: {"v5": sum(bool(q5(r).get(flag)) for r in rows), "v5_1": sum(bool(q51(r).get(flag)) for r in rows)} for flag in FLAGS}


def by_event(rows):
    out = {}
    for event_type in sorted({str(r.get("event_type") or "UNKNOWN") for r in rows}):
        group = [r for r in rows if str(r.get("event_type") or "UNKNOWN") == event_type]
        out[event_type] = {
            "N": len(group),
            "v5_valid": sum(bool(q5(r).get("overall_valid")) for r in group),
            "v5_1_valid": sum(bool(q51(r).get("overall_valid")) for r in group),
            "v5_high_quality": sum(bool(q5(r).get("high_quality_worry")) for r in group),
            "v5_1_high_quality": sum(bool(q51(r).get("high_quality_worry")) for r in group),
        }
    return out


def changed_reason(row):
    old, new = q5(row), q51(row)
    parts = []
    for key in ("overall_valid", "high_quality_worry"):
        if bool(old.get(key)) != bool(new.get(key)):
            parts.append(f"{key}: {old.get(key)} -> {new.get(key)}")
    for flag in FLAGS:
        if bool(old.get(flag)) != bool(new.get(flag)):
            parts.append(f"{flag}: {old.get(flag)} -> {new.get(flag)}")
    for dim in ("context_a_relevance", "context_b_relevance", "persona_grounding", "emergence"):
        if old.get(dim) != new.get(dim):
            parts.append(f"{dim}: {old.get(dim)} -> {new.get(dim)}")
    return "; ".join(parts)


def changed_cases(rows):
    out = []
    for row in rows:
        old, new = q5(row), q51(row)
        if bool(old.get("overall_valid")) == bool(new.get("overall_valid")) and bool(old.get("high_quality_worry")) == bool(new.get("high_quality_worry")) and not any(bool(old.get(f)) != bool(new.get(f)) for f in FLAGS):
            continue
        out.append({
            "sample_id": row_key(row, 0),
            "event_type": row.get("event_type"),
            "context_a": row.get("context_a"),
            "context_b": row.get("context_b"),
            "persona_summary": row.get("persona_summary"),
            "trigger": row.get("trigger"),
            "current_worry": row.get("current_worry"),
            "v5_result": {k: q5(row).get(k) for k in ("context_a_relevance", "context_b_relevance", "trigger_connection", "emergence", "naturalness", *FLAGS, "overall_valid", "high_quality_worry", "reason")},
            "v5_1_result": {k: q51(row).get(k) for k in (*DIMS, *FLAGS, "overall_valid", "high_quality_worry", "reason")},
            "changed_reason": changed_reason(row),
        })
    return out


def compact_case(row, category):
    return {
        "category": category,
        "sample_id": row_key(row, 0),
        "event_type": row.get("event_type"),
        "context_a": row.get("context_a"),
        "context_b": row.get("context_b"),
        "persona_summary": row.get("persona_summary"),
        "trigger": row.get("trigger"),
        "current_worry": row.get("current_worry"),
        "v5_result": {k: q5(row).get(k) for k in ("context_a_relevance", "context_b_relevance", "trigger_connection", "emergence", "naturalness", *FLAGS, "overall_valid", "high_quality_worry", "reason")},
        "v5_1_result": {k: q51(row).get(k) for k in (*DIMS, *FLAGS, "overall_valid", "high_quality_worry", "reason")},
        "changed_reason": changed_reason(row),
    }


def review_cases(rows):
    specs = [
        ("persona_family_grounding", lambda r: "가족들과의 평온한 일상" in (r.get("current_worry") or "")),
        ("diabetes_grounding", lambda r: "당뇨" in (r.get("current_worry") or "")),
        ("farming_grounding", lambda r: "농사" in (r.get("current_worry") or "") or "농부" in (r.get("current_worry") or "")),
        ("ambiguous_aedeul", lambda r: "애들" in ((r.get("trigger") or "") + (r.get("current_worry") or ""))),
        ("persona_event_ab0_hq", lambda r: r.get("event_type") == "PERSONA_EVENT" and q51(r).get("context_a_relevance") == 0 and q51(r).get("context_b_relevance") == 0 and q51(r).get("high_quality_worry")),
        ("loan_material_lecture_recap", lambda r: "자재비" in ((r.get("trigger") or "") + (r.get("current_worry") or "")) or "인강" in ((r.get("trigger") or "") + (r.get("current_worry") or ""))),
        ("recap_retained", lambda r: bool(q51(r).get("recap_failure"))),
    ]
    out = []
    seen = set()
    for category, pred in specs:
        for row in rows:
            if pred(row):
                key = (category, row_key(row, 0))
                if key not in seen:
                    out.append(compact_case(row, category))
                    seen.add(key)
    return out


def score_dist(rows, key, which):
    get = q51 if which == "v5_1" else q5
    c = Counter(get(r).get(key) for r in rows)
    return {0: c.get(0, 0), 1: c.get(1, 0), 2: c.get(2, 0)}


def example_lines(title, cases, predicate, limit=None):
    xs = [c for c in cases if predicate(c)]
    if limit:
        xs = xs[:limit]
    lines = [f"### {title}", "", f"- N: {len(xs)}"]
    for c in xs[:20]:
        n = c["v5_1_result"]
        lines.append(f"- `{c['sample_id']}` {c['event_type']} v5(valid/HQ)=({c['v5_result']['overall_valid']}/{c['v5_result']['high_quality_worry']}) v5.1=({n['overall_valid']}/{n['high_quality_worry']}) A/B/P=({n['context_a_relevance']}/{n['context_b_relevance']}/{n['persona_grounding']})")
        lines.append(f"  - Trigger: {c['trigger']}")
        lines.append(f"  - C: {c['current_worry']}")
        lines.append(f"  - Changed: {c['changed_reason']}")
        lines.append(f"  - v5.1 reason: {n['reason']}")
    lines.append("")
    return lines


def write_report(path, rows, changed, review, failed, input_path, output_path, changed_path, review_path, prompt_path):
    judged = [r for r in rows if isinstance(r.get("worry_quality_v5_1"), dict) and "error" not in r["worry_quality_v5_1"]]
    lines = [
        "# Future Worry Judge v5.1 Calibration",
        "",
        "## 1. 수정 목적",
        "",
        "v5의 strict A/B high-quality gate와 persona grounding 부재로 인한 unsupported_major_fact 오탐을 줄이되, recap/emergence 판정은 유지한다.",
        "",
        "## 2. 기존 v5 문제",
        "",
        "- v5 prompt는 persona_summary를 Judge input에 제공하지 않았다.",
        "- unsupported_major_fact는 Context A/B/Trigger만 grounding source로 보게 되어 있었다.",
        "- high_quality_worry는 모든 event_type에서 min(A relevance, B relevance)>=1을 강제했다.",
        "",
        "## 3. v5.1 변경사항",
        "",
        "- Persona summary를 legitimate grounding source로 추가.",
        "- persona_grounding 0/1/2 dimension 추가.",
        "- unsupported_major_fact는 명백한 concrete major fact 발명일 때만 true.",
        "- MEMORY_CONTINUATION과 PERSONA_EVENT의 high_quality post-check 분리.",
        "- PERSONA_EVENT에서는 A/B relevance가 0이어도 persona grounding이 충분하면 high_quality 가능.",
        "",
        "## 4. 전체 결과",
        "",
        f"- Input: `{input_path}`",
        f"- Output: `{output_path}`",
        f"- Changed cases: `{changed_path}`",
        f"- Review cases: `{review_path}`",
        f"- Prompt: `{prompt_path}`",
        f"- Total N: {len(judged)}",
        f"- v5 overall_valid: {sum(q5(r).get('overall_valid') for r in judged)} / {mean(bool(q5(r).get('overall_valid')) for r in judged)}",
        f"- v5.1 overall_valid: {sum(q51(r).get('overall_valid') for r in judged)} / {mean(bool(q51(r).get('overall_valid')) for r in judged)}",
        f"- v5 high_quality: {sum(q5(r).get('high_quality_worry') for r in judged)} / {mean(bool(q5(r).get('high_quality_worry')) for r in judged)}",
        f"- v5.1 high_quality: {sum(q51(r).get('high_quality_worry') for r in judged)} / {mean(bool(q51(r).get('high_quality_worry')) for r in judged)}",
        f"- Failed rows: {len(failed)}",
        "",
        "## 5. Event Type별 결과",
        "",
        "| event_type | N | v5 valid | v5.1 valid | v5 HQ | v5.1 HQ |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for event_type, m in by_event(judged).items():
        lines.append(f"| {event_type} | {m['N']} | {m['v5_valid']} | {m['v5_1_valid']} | {m['v5_high_quality']} | {m['v5_1_high_quality']} |")
    lines += ["", "## 6. Failure 분석", "", "| failure | v5 | v5.1 |", "|---|---:|---:|"]
    for flag, counts in failure_counts(judged).items():
        lines.append(f"| {flag} | {counts['v5']} | {counts['v5_1']} |")
    lines += [
        "",
        "## 7. Transition matrix",
        "",
        "### overall_valid",
        "",
        json.dumps(transition(judged, "overall_valid"), ensure_ascii=False),
        "",
        "### high_quality_worry",
        "",
        json.dumps(transition(judged, "high_quality_worry"), ensure_ascii=False),
        "",
        "## 8. Score distributions",
        "",
        "| metric | v5 0/1/2 | v5.1 0/1/2 |",
        "|---|---|---|",
    ]
    for key in ("context_a_relevance", "context_b_relevance", "persona_grounding", "trigger_connection", "emergence", "naturalness"):
        lines.append(f"| {key} | {score_dist(judged, key, 'v5')} | {score_dist(judged, key, 'v5_1')} |")
    lines += ["", "## 9. v5 → v5.1 변경 케이스", "", f"- Changed case count: {len(changed)}", ""]
    lines += example_lines("overall invalid -> valid", changed, lambda c: not c["v5_result"]["overall_valid"] and c["v5_1_result"]["overall_valid"])
    lines += example_lines("overall valid -> invalid", changed, lambda c: c["v5_result"]["overall_valid"] and not c["v5_1_result"]["overall_valid"])
    lines += example_lines("HQ false -> true", changed, lambda c: not c["v5_result"]["high_quality_worry"] and c["v5_1_result"]["high_quality_worry"])
    lines += example_lines("HQ true -> false", changed, lambda c: c["v5_result"]["high_quality_worry"] and not c["v5_1_result"]["high_quality_worry"])
    lines += ["## 10. 대표 사례 분석", ""]
    lines += example_lines("persona family grounding cases", review, lambda c: c["category"] == "persona_family_grounding")
    lines += example_lines("diabetes grounding cases", review, lambda c: c["category"] == "diabetes_grounding")
    lines += example_lines("farming grounding cases", review, lambda c: c["category"] == "farming_grounding")
    lines += example_lines("ambiguous 애들 cases", review, lambda c: c["category"] == "ambiguous_aedeul")
    lines += example_lines("PERSONA_EVENT A/B low but high after v5.1", review, lambda c: c["category"] == "persona_event_ab0_hq")
    lines += example_lines("loan/material/lecture recap cases", review, lambda c: c["category"] == "loan_material_lecture_recap")
    lines += example_lines("recap retained", review, lambda c: c["category"] == "recap_retained")
    lines += [
        "## 9. 남아있는 오탐/미탐",
        "",
        "v5.1 still uses the same model family for synthetic judging. Cases with high persona_grounding and no A/B relevance should be manually checked because they may be good persona-event worries or may simply echo persona text.",
        "",
        "## 10. 다음 calibration 제안",
        "",
        "Use the changed-cases JSONL for human review first, especially unsupported_major_fact flips, PERSONA_EVENT high-quality flips, and recap retained cases. Do not tune the prompt again before human agreement is measured.",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(path, "\n".join(lines) + "\n")


def main():
    args = parse_args()
    rows, changed, failed = rejudge(args)
    judged = [r for r in rows if isinstance(r.get("worry_quality_v5_1"), dict) and "error" not in r["worry_quality_v5_1"]]
    summary = {
        "N": len(judged),
        "v5_overall_valid": sum(bool(q5(r).get("overall_valid")) for r in judged),
        "v5_1_overall_valid": sum(bool(q51(r).get("overall_valid")) for r in judged),
        "v5_high_quality": sum(bool(q5(r).get("high_quality_worry")) for r in judged),
        "v5_1_high_quality": sum(bool(q51(r).get("high_quality_worry")) for r in judged),
        "overall_transition": transition(judged, "overall_valid"),
        "high_quality_transition": transition(judged, "high_quality_worry"),
        "failure_counts": failure_counts(judged),
        "by_event_type": by_event(judged),
        "changed_cases": len(changed),
        "failed": len(failed),
        "output": str(args.output),
        "changed_cases_path": str(args.changed_cases),
        "report": str(args.report),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
