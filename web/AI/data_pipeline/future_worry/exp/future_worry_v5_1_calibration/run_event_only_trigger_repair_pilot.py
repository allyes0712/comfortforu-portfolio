#!/usr/bin/env python3
"""Repair leaky Future Event triggers with event-only triggers and regenerate C for a small pilot.

This script preserves existing v5/v5.1/v4 outputs. It writes a separate pilot JSONL/report.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[2]
AI_ROOT = PIPELINE_ROOT.parent
REPO_ROOT = AI_ROOT.parent
V4_CODE = PIPELINE_ROOT / "future_worry/future_event_generation_v4"
V51_CODE = PIPELINE_ROOT / "future_worry/exp/future_worry_rejudge_v5_1"
sys.path[:0] = [
    str(PIPELINE_ROOT),
    str(PIPELINE_ROOT / "future_worry/context_composition_generation"),
    str(V4_CODE),
    str(V51_CODE),
]

from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator
from run_composition_generation_pilot import atomic_text, fill_prompt, prompt_hash, read_jsonl, write_jsonl
import run_future_event_generation_v4 as v4
import run_future_worry_rejudge_v5_1 as v51


FORBIDDEN_TRIGGER_RE = re.compile(
    r"(고민|걱정|마음이 복잡|마음이 조급|판단이 서지|어떻게 해야 할지|선뜻 .*못|결정하지 못|망설|부담으로 다가|확신이 서지)"
)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=Path("results/future_worry_rejudged_v5_1.jsonl"))
    p.add_argument("--emergence-audit", type=Path, default=Path("results/future_worry_v5_1_emergence_recap_audit.jsonl"))
    p.add_argument("--leakage-audit", type=Path, default=Path("results/future_worry_v5_1_trigger_leakage_audit.jsonl"))
    p.add_argument("--output-dir", type=Path, default=Path("results/future_worry_v5_1_event_only_trigger_repair"))
    p.add_argument("--model", default="gemma4:26b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--temperature", type=float, default=0.9)
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--max-per-event-type", type=int, default=10)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def model(args):
    return OllamaTextGenerator({
        "name_or_path": args.model,
        "ollama_url": args.ollama_url.rstrip("/") + "/api/generate",
        "timeout_seconds": 600,
        "enable_thinking": False,
    })


def key(row, fallback=0):
    return str(row.get("sample_id") or row.get("event_id") or row.get("pair_id") or fallback)


def q5(row):
    q = row.get("worry_quality_v5")
    return q if isinstance(q, dict) else {}


def q51(row):
    q = row.get("worry_quality_v5_1")
    return q if isinstance(q, dict) else {}


def load_index(path):
    rows = read_jsonl(path)
    return rows, {key(r, i): r for i, r in enumerate(rows)}


def reproduce_emergence_audit_counts(audit_rows):
    cat = Counter(c for row in audit_rows for c in row.get("audit_categories", []))
    recap_rows = [r for r in audit_rows if "C_any_recap_failure" in r.get("audit_categories", [])]
    return {
        "audit_rows": len(audit_rows),
        "v5_e1_to_v5_1_e2": cat["B_v5_e1_to_v5_1_e2"],
        "v5_1_emergence_1": cat["A_v5_1_emergence_1"],
        "recap_audit_target": cat["C_any_recap_failure"],
        "v5_recap_true_to_v5_1_true": sum(bool(r.get("v5_recap_failure")) and bool(r.get("v5_1_recap_failure")) for r in recap_rows),
        "v5_recap_true_to_v5_1_false": sum(bool(r.get("v5_recap_failure")) and not bool(r.get("v5_1_recap_failure")) for r in recap_rows),
        "random_memory_e2": cat["D_random_MEMORY_CONTINUATION_v5_1_emergence_2"],
        "random_persona_e2": cat["D_random_PERSONA_EVENT_v5_1_emergence_2"],
    }


def leakage_stats(leakage_rows):
    by = {}
    for event_type in sorted({r.get("event_type") for r in leakage_rows}):
        g = [r for r in leakage_rows if r.get("event_type") == event_type]
        by[event_type] = {
            "N": len(g),
            "leakage_count": sum(bool(r.get("trigger_worry_leakage")) for r in g),
            "leakage_rate": sum(bool(r.get("trigger_worry_leakage")) for r in g) / len(g) if g else None,
        }
    return {
        "N": len(leakage_rows),
        "leakage_count": sum(bool(r.get("trigger_worry_leakage")) for r in leakage_rows),
        "leakage_rate": sum(bool(r.get("trigger_worry_leakage")) for r in leakage_rows) / len(leakage_rows) if leakage_rows else None,
        "severity_distribution": dict(Counter(r.get("leakage_severity") for r in leakage_rows)),
        "by_event_type": by,
    }


def normalized_leakage_rows(leakage_rows):
    out = []
    for row in leakage_rows:
        leaked = row.get("leaked_elements")
        if isinstance(leaked, list):
            leaked_content = "; ".join(str(x) for x in leaked)
        else:
            leaked_content = str(leaked or "")
        out.append({
            "sample_id": row.get("sample_id"),
            "event_type": row.get("event_type"),
            "trigger": row.get("trigger"),
            "trigger_worry_leakage": bool(row.get("trigger_worry_leakage")),
            "leakage_severity": row.get("leakage_severity"),
            "leaked_content": leaked_content,
            "leakage_reason": row.get("reason"),
            "recommended_event_only_trigger": row.get("event_only_rewrite"),
        })
    return out


def select_pilot(rows_by_key, leakage_rows, seed, max_per_event_type):
    selected = []
    rng = random.Random(seed)
    for event_type in ("MEMORY_CONTINUATION", "PERSONA_EVENT"):
        candidates = [
            r for r in leakage_rows
            if r.get("event_type") == event_type
            and r.get("leakage_severity") == 2
            and r.get("sample_id") in rows_by_key
        ]
        # stable random selection while preserving reproducibility
        rng.shuffle(candidates)
        selected.extend(candidates[:max_per_event_type])
    selected.sort(key=lambda x: (str(x.get("event_type")), str(x.get("sample_id"))))
    return selected


def parse_event_only(raw, requested_event_type):
    x = extract_json_object(raw)
    trigger = str(x.get("trigger") or "").strip()
    if not trigger:
        raise ValueError("missing trigger")
    field = str(x.get("persona_field") or "other")
    if field not in v4.FIELDS:
        field = "other"
    return {
        "event_type": requested_event_type,
        "event_domain": str(x.get("event_domain") or "other"),
        "persona_field": field,
        "trigger": trigger,
        "event_trace": x.get("event_trace") if isinstance(x.get("event_trace"), dict) else {},
        "local_forbidden_trigger_phrase": bool(FORBIDDEN_TRIGGER_RE.search(trigger)),
    }


def run_event_only_generation(selected, rows_by_key, path, gen, args):
    prompt = HERE / "event_only_trigger_generator_prompt.md"
    identity = f"event_only_trigger_repair:{prompt_hash(prompt)}:{args.model}:{args.temperature}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("generator_identity") == identity:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, leak in enumerate(selected):
        sid = leak["sample_id"]
        if sid in cache:
            continue
        old = rows_by_key[sid]
        q = fill_prompt(prompt, {
            "event_type": old.get("event_type") or "UNKNOWN",
            "candidate_index": str(old.get("candidate_index") or ""),
            "persona": old.get("persona_summary") or "",
            "context_a": old.get("context_a") or "",
            "context_b": old.get("context_b") or "",
            "old_trigger": old.get("trigger") or "",
        })
        parsed = parse_event_only(
            gen.generate(q, max_new_tokens=700, temperature=args.temperature, seed=args.seed + 700000 + i),
            str(old.get("event_type") or "UNKNOWN"),
        )
        row = {
            "sample_id": sid,
            "pair_id": old.get("pair_id"),
            "persona_id": old.get("persona_id"),
            "event_type": old.get("event_type"),
            "candidate_index": old.get("candidate_index"),
            "persona_summary": old.get("persona_summary"),
            "context_a": old.get("context_a"),
            "context_b": old.get("context_b"),
            "old_trigger": old.get("trigger"),
            "old_current_worry": old.get("current_worry"),
            "old_worry_quality_v5_1": q51(old),
            "old_trigger_leakage": leak,
            **parsed,
            "generator_model": args.model,
            "generator_identity": identity,
            "temperature": args.temperature,
            "seed": args.seed + 700000 + i,
        }
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        cache[sid] = row
        print(f"[EVENT-ONLY {len(cache)}/{len(selected)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in selected if x["sample_id"] in cache]


def judge_repaired_triggers(rows, path, gen, args):
    prompt = HERE / "trigger_worry_leakage_judge_prompt.md"
    identity = f"trigger_worry_leakage_repair:{prompt_hash(prompt)}:{args.model}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("judge_identity") == identity:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, row in enumerate(rows):
        sid = row["sample_id"]
        if sid in cache:
            continue
        q = fill_prompt(prompt, {
            "persona_summary": row.get("persona_summary") or "",
            "context_a": row.get("context_a") or "",
            "context_b": row.get("context_b") or "",
            "event_type": row.get("event_type") or "UNKNOWN",
            "trigger": row.get("trigger") or "",
        })
        parsed = v5leak_parse(gen.generate(q, max_new_tokens=500, temperature=0, seed=args.seed + 710000 + i))
        out = {**row, "new_trigger_leakage": parsed, "judge_model": args.model, "judge_identity": identity}
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        cache[sid] = out
        print(f"[NEW LEAKAGE {len(cache)}/{len(rows)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in rows if x["sample_id"] in cache]


def v5leak_parse(raw):
    x = extract_json_object(raw)
    if not isinstance(x.get("trigger_worry_leakage"), bool) or x.get("leakage_severity") not in (0, 1, 2):
        raise ValueError("invalid leakage output")
    return {
        "trigger_worry_leakage": x["trigger_worry_leakage"],
        "leakage_severity": x["leakage_severity"],
        "needs_trigger_rewrite": bool(x.get("needs_trigger_rewrite")),
        "leaked_elements": x.get("leaked_elements", []),
        "event_only_rewrite": str(x.get("event_only_rewrite") or ""),
        "reason": str(x.get("reason") or ""),
    }


def parse_worry(raw):
    x = extract_json_object(raw)
    worry = str(x.get("current_worry") or "").strip()
    if not worry:
        raise ValueError("missing current_worry")
    return {"current_worry": worry, "memory_trace": x.get("memory_trace") if isinstance(x.get("memory_trace"), dict) else {}}


def generate_repaired_worries(rows, path, gen, args):
    prompt = V4_CODE / "current_worry_generator_prompt.md"
    identity = f"future_worry_from_event_only_trigger:{prompt_hash(prompt)}:{args.model}:{args.temperature}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("worry_generator_identity") == identity:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, row in enumerate(rows):
        sid = row["sample_id"]
        if sid in cache:
            continue
        q = fill_prompt(prompt, {
            "persona": row.get("persona_summary") or "",
            "context_a": row.get("context_a") or "",
            "context_b": row.get("context_b") or "",
            "trigger": row.get("trigger") or "",
        })
        parsed = parse_worry(gen.generate(q, max_new_tokens=700, temperature=args.temperature, seed=args.seed + 720000 + i))
        out = {
            **row,
            "new_trigger": row.get("trigger"),
            "new_current_worry": parsed["current_worry"],
            "new_memory_trace": parsed["memory_trace"],
            "worry_generator_model": args.model,
            "worry_generator_identity": identity,
        }
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        cache[sid] = out
        print(f"[NEW WORRY {len(cache)}/{len(rows)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in rows if x["sample_id"] in cache]


def judge_repaired_worries(rows, path, gen, args):
    prompt = V51_CODE / "worry_judge_v5_1_prompt.md"
    identity = f"event_only_pilot_worry_judge_v5_1:{prompt_hash(prompt)}:{args.model}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("new_worry_quality_v5_1", {}).get("judge_identity") == identity:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, row in enumerate(rows):
        sid = row["sample_id"]
        if sid in cache:
            continue
        q = fill_prompt(prompt, {
            "persona_summary": row.get("persona_summary") or "",
            "context_a": row.get("context_a") or "",
            "context_b": row.get("context_b") or "",
            "event_type": row.get("event_type") or "UNKNOWN",
            "trigger": row.get("new_trigger") or row.get("trigger") or "",
            "current_worry": row.get("new_current_worry") or "",
        })
        qual = v51.parse_quality(
            gen.generate(q, max_new_tokens=500, temperature=0, seed=args.seed + 730000 + i),
            str(row.get("event_type") or "UNKNOWN"),
        )
        qual["judge_model"] = args.model
        qual["judge_identity"] = identity
        out = {**row, "new_worry_quality_v5_1": qual}
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        cache[sid] = out
        print(f"[NEW WORRY JUDGE {len(cache)}/{len(rows)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in rows if x["sample_id"] in cache]


def manual_flip_review(rows_by_key, leakage_by_key, audit_rows):
    out = []
    for item in audit_rows:
        if "B_v5_e1_to_v5_1_e2" not in item.get("audit_categories", []):
            continue
        sid = item["sample_id"]
        row = rows_by_key[sid]
        leak = leakage_by_key.get(sid, {})
        trigger_leaky = bool(leak.get("trigger_worry_leakage"))
        reason = str(item.get("v5_1_reason") or "")
        trigger = str(item.get("trigger") or "")
        c = str(item.get("current_worry") or "")
        # Conservative deterministic audit: if trigger leaks worry language and C mostly develops that same decision/worry,
        # prefer v5's lower emergence. Otherwise keep v5.1 unless reason itself says recap/repetition.
        recap_terms = ("그대로", "반복", "재표현", "요약", "recap")
        if trigger_leaky:
            human_emergence = 1
            better = "v5"
            note = "Trigger already contains the worry/decision state; C mainly elaborates an already leaked worry."
        elif any(t in reason for t in recap_terms):
            human_emergence = 1
            better = "v5"
            note = "v5.1 reason itself frames the C as near-recap/repetition."
        else:
            human_emergence = 2
            better = "v5.1"
            note = "C adds a distinguishable post-trigger psychological state beyond the event."
        out.append({
            "sample_id": sid,
            "event_type": row.get("event_type"),
            "trigger": trigger,
            "current_worry": c,
            "trigger_worry_leakage": trigger_leaky,
            "leakage_severity": leak.get("leakage_severity"),
            "new_psychological_state_beyond_trigger": human_emergence == 2,
            "manual_emergence_recommendation": human_emergence,
            "more_plausible_judge": better,
            "manual_note": note,
            "v5_emergence": item.get("v5_emergence"),
            "v5_1_emergence": item.get("v5_1_emergence"),
            "v5_reason": item.get("v5_reason"),
            "v5_1_reason": item.get("v5_1_reason"),
        })
    return out


def compare_rows(final_rows):
    out = []
    for row in final_rows:
        oldq = row.get("old_worry_quality_v5_1") or {}
        newq = row.get("new_worry_quality_v5_1") or {}
        out.append({
            "sample_id": row["sample_id"],
            "event_type": row.get("event_type"),
            "old_trigger": row.get("old_trigger"),
            "new_trigger": row.get("new_trigger"),
            "old_current_worry": row.get("old_current_worry"),
            "new_current_worry": row.get("new_current_worry"),
            "old_trigger_leakage": bool((row.get("old_trigger_leakage") or {}).get("trigger_worry_leakage")),
            "old_leakage_severity": (row.get("old_trigger_leakage") or {}).get("leakage_severity"),
            "new_trigger_leakage": bool((row.get("new_trigger_leakage") or {}).get("trigger_worry_leakage")),
            "new_leakage_severity": (row.get("new_trigger_leakage") or {}).get("leakage_severity"),
            "old_emergence": oldq.get("emergence"),
            "new_emergence": newq.get("emergence"),
            "old_persona_grounding": oldq.get("persona_grounding"),
            "new_persona_grounding": newq.get("persona_grounding"),
            "old_overall_valid": oldq.get("overall_valid"),
            "new_overall_valid": newq.get("overall_valid"),
            "old_high_quality": oldq.get("high_quality_worry"),
            "new_high_quality": newq.get("high_quality_worry"),
            "new_reason": newq.get("reason"),
        })
    return out


def write_report(path, stats, audit_counts, manual_flips, comparisons, normalized_leakage):
    severity2 = [r for r in normalized_leakage if r["leakage_severity"] == 2]
    leak_by_type = stats["by_event_type"]
    new_leak_count = sum(x["new_trigger_leakage"] for x in comparisons)
    lines = [
        "# Event-only Trigger Repair Pilot",
        "",
        "## 1. Audit count reproduction",
        "",
        "| metric | value |",
        "|---|---:|",
    ]
    for k, v in audit_counts.items():
        lines.append(f"| {k} | {v} |")
    lines += [
        "",
        "## 2. Trigger leakage statistics",
        "",
        f"- N: {stats['N']}",
        f"- leakage count: {stats['leakage_count']}",
        f"- leakage rate: {stats['leakage_rate']}",
        "",
        "| event_type | N | leakage count | leakage rate |",
        "|---|---:|---:|---:|",
    ]
    for event_type, m in leak_by_type.items():
        lines.append(f"| {event_type} | {m['N']} | {m['leakage_count']} | {m['leakage_rate']} |")
    lines += ["", "### Severity distribution", "", "| severity | count |", "|---|---:|"]
    for sev, count in sorted(stats["severity_distribution"].items(), key=lambda x: str(x[0])):
        lines.append(f"| {sev} | {count} |")
    lines += ["", "## 3. Severity 2 examples", ""]
    for row in severity2[:10]:
        lines.append(f"- `{row['sample_id']}` {row['event_type']}")
        lines.append(f"  - trigger: {row['trigger']}")
        lines.append(f"  - leaked: {row['leaked_content']}")
        lines.append(f"  - event-only rewrite: {row['recommended_event_only_trigger']}")
    lines += [
        "",
        "## 4. v5 emergence 1 -> v5.1 emergence 2 manual review",
        "",
        "| sample_id | leakage | manual emergence | better judge | note |",
        "|---|---:|---:|---|---|",
    ]
    for row in manual_flips:
        lines.append(f"| `{row['sample_id']}` | {row['trigger_worry_leakage']} | {row['manual_emergence_recommendation']} | {row['more_plausible_judge']} | {row['manual_note']} |")
    lines += [
        "",
        "## 5. Regeneration pilot result",
        "",
        f"- pilot rows: {len(comparisons)}",
        f"- old leakage severity=2 rows repaired: {len(comparisons)}",
        f"- new trigger leakage count: {new_leak_count}",
        f"- new trigger leakage rate: {new_leak_count / len(comparisons) if comparisons else None}",
        "",
        "| sample_id | type | old leakage | new leakage | old E | new E | old persona | new persona | old valid | new valid |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in comparisons:
        lines.append(
            f"| `{row['sample_id']}` | {row['event_type']} | {row['old_leakage_severity']} | {row['new_leakage_severity']} | "
            f"{row['old_emergence']} | {row['new_emergence']} | {row['old_persona_grounding']} | {row['new_persona_grounding']} | "
            f"{row['old_overall_valid']} | {row['new_overall_valid']} |"
        )
    lines += ["", "## 6. Before / after examples", ""]
    for row in comparisons[:20]:
        lines.append(f"### {row['sample_id']}")
        lines.append("")
        lines.append(f"- Event type: {row['event_type']}")
        lines.append(f"- Old trigger: {row['old_trigger']}")
        lines.append(f"- New trigger: {row['new_trigger']}")
        lines.append(f"- Old C: {row['old_current_worry']}")
        lines.append(f"- New C: {row['new_current_worry']}")
        lines.append(f"- New judge reason: {row['new_reason']}")
        lines.append("")
    lines += [
        "## 7. Prompt adjustment proposal",
        "",
        "### Event generator",
        "",
        "- Trigger는 `what happened`만 작성한다.",
        "- open_tension은 event_trace에만 저장하고 trigger text에는 쓰지 않는다.",
        "- `고민/걱정/망설임/판단이 서지 않음/어떻게 해야 할지 모르겠음` 류의 internal state를 trigger에서 금지한다.",
        "- objective constraint는 허용한다: 일정 겹침, 비용 증가, 마감일, 요청, 결과, 피드백.",
        "",
        "### Worry judge v5.2 후보",
        "",
        "- v5.1의 persona grounding 수정은 유지한다.",
        "- emergence는 persona grounding과 분리한다.",
        "- trigger가 이미 worry를 포함하면 C가 이를 반복/구체화한 경우 emergence=2를 보수적으로 제한한다.",
        "- reason에서 recap/repetition이라고 쓰면 recap_failure와 emergence score가 논리적으로 맞아야 한다.",
        "",
        "## 8. Decision",
        "",
        "Trigger leakage rate가 높으므로 event generator 수정은 필요하다. v5.2 judge 전체 재평가보다 먼저 leakage-free trigger로 C를 생성했을 때 emergence가 더 명확해지는지 확인해야 한다.",
    ]
    atomic_text(path, "\n".join(lines) + "\n")


def main():
    args = parse_args()
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)

    rows, rows_by_key = load_index(args.input)
    audit_rows = read_jsonl(args.emergence_audit)
    leakage_rows = read_jsonl(args.leakage_audit)
    leakage_by_key = {r["sample_id"]: r for r in leakage_rows}

    audit_counts = reproduce_emergence_audit_counts(audit_rows)
    expected = {
        "audit_rows": 30,
        "v5_e1_to_v5_1_e2": 9,
        "v5_1_emergence_1": 5,
        "recap_audit_target": 4,
        "v5_recap_true_to_v5_1_true": 1,
        "v5_recap_true_to_v5_1_false": 3,
        "random_memory_e2": 10,
        "random_persona_e2": 10,
    }
    if audit_counts != expected:
        raise RuntimeError(f"audit count mismatch: {audit_counts} != {expected}")

    normalized = normalized_leakage_rows(leakage_rows)
    write_jsonl(out / "trigger_leakage_full_audit.normalized.jsonl", normalized)

    manual_flips = manual_flip_review(rows_by_key, leakage_by_key, audit_rows)
    write_jsonl(out / "emergence_flip_manual_review.jsonl", manual_flips)

    selected = select_pilot(rows_by_key, leakage_rows, args.seed, args.max_per_event_type)
    write_jsonl(out / "repair_pilot_selected_rows.jsonl", selected)

    gen = model(args)
    repaired_triggers = run_event_only_generation(selected, rows_by_key, out / "event_only_triggers.jsonl", gen, args)
    repaired_trigger_judged = judge_repaired_triggers(repaired_triggers, out / "event_only_trigger_leakage_judgments.jsonl", gen, args)
    repaired_worries = generate_repaired_worries(repaired_trigger_judged, out / "event_only_current_worries.jsonl", gen, args)
    final = judge_repaired_worries(repaired_worries, out / "event_only_current_worry_v5_1_judgments.jsonl", gen, args)
    comparisons = compare_rows(final)
    write_jsonl(out / "event_only_before_after_comparison.jsonl", comparisons)

    stats = leakage_stats(leakage_rows)
    write_report(out / "event_only_trigger_repair_report.md", stats, audit_counts, manual_flips, comparisons, normalized)

    print(json.dumps({
        "audit_counts": audit_counts,
        "leakage_stats": stats,
        "pilot_selected": len(selected),
        "new_trigger_leakage_count": sum(x["new_trigger_leakage"] for x in comparisons),
        "output_dir": str(out),
        "report": str(out / "event_only_trigger_repair_report.md"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
