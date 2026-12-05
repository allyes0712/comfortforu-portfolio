#!/usr/bin/env python3
"""Audit v5.1 emergence/recap consistency and trigger worry leakage."""
from __future__ import annotations

import argparse
import json
import random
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


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=Path("results/future_worry_rejudged_v5_1.jsonl"))
    p.add_argument("--emergence-audit", type=Path, default=Path("results/future_worry_v5_1_emergence_recap_audit.jsonl"))
    p.add_argument("--leakage-output", type=Path, default=Path("results/future_worry_v5_1_trigger_leakage_audit.jsonl"))
    p.add_argument("--report", type=Path, default=Path("results/future_worry_v5_1_calibration_audit_report.md"))
    p.add_argument("--model", default="gemma4:26b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def model(args):
    return OllamaTextGenerator({"name_or_path": args.model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def q5(row):
    return row.get("worry_quality_v5") if isinstance(row.get("worry_quality_v5"), dict) else {}


def q51(row):
    return row.get("worry_quality_v5_1") if isinstance(row.get("worry_quality_v5_1"), dict) else {}


def key(row, fallback=0):
    return str(row.get("sample_id") or row.get("event_id") or row.get("pair_id") or fallback)


def stats(rows):
    by_event = {}
    for event_type in sorted({r.get("event_type") for r in rows}):
        group = [r for r in rows if r.get("event_type") == event_type]
        by_event[event_type] = {
            "N": len(group),
            "v5_valid": sum(bool(q5(r).get("overall_valid")) for r in group),
            "v5_1_valid": sum(bool(q51(r).get("overall_valid")) for r in group),
            "v5_high_quality": sum(bool(q5(r).get("high_quality_worry")) for r in group),
            "v5_1_high_quality": sum(bool(q51(r).get("high_quality_worry")) for r in group),
        }
    return {
        "N": len(rows),
        "v5": {
            "valid": sum(bool(q5(r).get("overall_valid")) for r in rows),
            "high_quality": sum(bool(q5(r).get("high_quality_worry")) for r in rows),
            "unsupported_major_fact": sum(bool(q5(r).get("unsupported_major_fact")) for r in rows),
            "recap_failure": sum(bool(q5(r).get("recap_failure")) for r in rows),
            "generic_worry_failure": sum(bool(q5(r).get("generic_worry_failure")) for r in rows),
            "context_contradiction": sum(bool(q5(r).get("context_contradiction")) for r in rows),
        },
        "v5_1": {
            "valid": sum(bool(q51(r).get("overall_valid")) for r in rows),
            "high_quality": sum(bool(q51(r).get("high_quality_worry")) for r in rows),
            "unsupported_major_fact": sum(bool(q51(r).get("unsupported_major_fact")) for r in rows),
            "recap_failure": sum(bool(q51(r).get("recap_failure")) for r in rows),
            "generic_worry_failure": sum(bool(q51(r).get("generic_worry_failure")) for r in rows),
            "context_contradiction": sum(bool(q51(r).get("context_contradiction")) for r in rows),
        },
        "by_event_type": by_event,
    }


def audit_row(row, categories):
    return {
        "audit_categories": categories,
        "sample_id": key(row),
        "event_type": row.get("event_type"),
        "context_a": row.get("context_a"),
        "context_b": row.get("context_b"),
        "persona_summary": row.get("persona_summary"),
        "trigger": row.get("trigger"),
        "current_worry": row.get("current_worry"),
        "v5_emergence": q5(row).get("emergence"),
        "v5_recap_failure": q5(row).get("recap_failure"),
        "v5_1_emergence": q51(row).get("emergence"),
        "v5_1_recap_failure": q51(row).get("recap_failure"),
        "v5_reason": q5(row).get("reason"),
        "v5_1_reason": q51(row).get("reason"),
    }


def emergence_audit(rows, seed):
    out = {}
    for row in rows:
        cats = []
        if q51(row).get("emergence") == 1:
            cats.append("A_v5_1_emergence_1")
        if q5(row).get("emergence") == 1 and q51(row).get("emergence") == 2:
            cats.append("B_v5_e1_to_v5_1_e2")
        if q5(row).get("recap_failure") or q51(row).get("recap_failure"):
            cats.append("C_any_recap_failure")
        if cats:
            out[key(row)] = audit_row(row, cats)
    rng = random.Random(seed)
    for event_type in ("MEMORY_CONTINUATION", "PERSONA_EVENT"):
        candidates = [r for r in rows if r.get("event_type") == event_type and q51(r).get("emergence") == 2]
        rng.shuffle(candidates)
        for row in candidates[:10]:
            item = out.setdefault(key(row), audit_row(row, []))
            item["audit_categories"].append(f"D_random_{event_type}_v5_1_emergence_2")
    return list(out.values())


def parse_leakage(raw):
    x = extract_json_object(raw)
    if not isinstance(x.get("trigger_worry_leakage"), bool):
        raise ValueError("invalid leakage boolean")
    if x.get("leakage_severity") not in (0, 1, 2):
        raise ValueError("invalid leakage severity")
    if not isinstance(x.get("needs_trigger_rewrite"), bool):
        raise ValueError("invalid rewrite flag")
    return {
        "trigger_worry_leakage": x["trigger_worry_leakage"],
        "leakage_severity": x["leakage_severity"],
        "needs_trigger_rewrite": x["needs_trigger_rewrite"],
        "leaked_elements": x.get("leaked_elements", []),
        "event_only_rewrite": str(x.get("event_only_rewrite") or ""),
        "reason": str(x.get("reason") or ""),
    }


def leakage_audit(rows, args):
    prompt = HERE / "trigger_worry_leakage_judge_prompt.md"
    judge_id = f"trigger_worry_leakage:{prompt_hash(prompt)}:{args.model}"
    cache = {}
    if args.resume and args.leakage_output.exists():
        for i, row in enumerate(read_jsonl(args.leakage_output)):
            if row.get("judge_identity") == judge_id:
                cache[key(row, i)] = row
    if not args.resume:
        write_jsonl(args.leakage_output, [])
    gen = model(args)
    failed = []
    for i, row in enumerate(rows):
        row_id = key(row, i)
        if row_id in cache:
            continue
        q = fill_prompt(prompt, {
            "persona_summary": row.get("persona_summary") or "",
            "context_a": row.get("context_a") or "",
            "context_b": row.get("context_b") or "",
            "event_type": row.get("event_type") or "UNKNOWN",
            "trigger": row.get("trigger") or "",
        })
        try:
            judged = {
                "sample_id": row_id,
                "event_type": row.get("event_type"),
                "trigger": row.get("trigger"),
                **parse_leakage(gen.generate(q, max_new_tokens=500, temperature=0, seed=args.seed + 100000 + i)),
                "judge_model": args.model,
                "judge_identity": judge_id,
            }
            with args.leakage_output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(judged, ensure_ascii=False) + "\n")
            cache[row_id] = judged
            print(f"[LEAKAGE {len(cache)}/{len(rows)}] {row_id}", flush=True)
        except Exception as e:
            failed.append({"sample_id": row_id, "error": repr(e)})
    ordered = [cache[key(r, i)] for i, r in enumerate(rows) if key(r, i) in cache]
    write_jsonl(args.leakage_output, ordered)
    return ordered, failed


def reason_mismatch(rows):
    terms = ("그대로 반복", "recap", "요약", "재표현", "반복", "paraphrase", "되풀이")
    bad = []
    for row in rows:
        reason = str(q51(row).get("reason") or "")
        if q51(row).get("emergence") == 1 and not q51(row).get("recap_failure") and any(t in reason for t in terms):
            bad.append(row)
        if q51(row).get("emergence") == 2 and q51(row).get("recap_failure"):
            bad.append(row)
    return bad


def write_report(path, rows, em_audit, leakage, leakage_failed):
    s = stats(rows)
    leak_by_type = {}
    for event_type in sorted({x.get("event_type") for x in leakage}):
        group = [x for x in leakage if x.get("event_type") == event_type]
        leak_by_type[event_type] = {"total": len(group), "leakage_count": sum(x["trigger_worry_leakage"] for x in group), "leakage_rate": mean(x["trigger_worry_leakage"] for x in group), "rewrite_count": sum(x["needs_trigger_rewrite"] for x in group)}
    mismatches = reason_mismatch(rows)
    high_leak = sorted(leakage, key=lambda x: (x["leakage_severity"], x["trigger_worry_leakage"]), reverse=True)[:10]
    cat_counts = Counter(cat for row in em_audit for cat in row["audit_categories"])
    lines = [
        "# Future Worry v5.1 Emergence and Trigger Leakage Audit",
        "",
        "## 1. v5.1 통계 재현 결과",
        "",
        f"- N: {s['N']}",
        f"- v5 valid: {s['v5']['valid']}/73",
        f"- v5 high quality: {s['v5']['high_quality']}/73",
        f"- v5 unsupported_major_fact: {s['v5']['unsupported_major_fact']}",
        f"- v5 recap_failure: {s['v5']['recap_failure']}",
        f"- v5 generic_worry_failure: {s['v5']['generic_worry_failure']}",
        f"- v5 context_contradiction: {s['v5']['context_contradiction']}",
        f"- v5.1 valid: {s['v5_1']['valid']}/73",
        f"- v5.1 high quality: {s['v5_1']['high_quality']}/73",
        f"- v5.1 unsupported_major_fact: {s['v5_1']['unsupported_major_fact']}",
        f"- v5.1 recap_failure: {s['v5_1']['recap_failure']}",
        f"- v5.1 generic_worry_failure: {s['v5_1']['generic_worry_failure']}",
        f"- v5.1 context_contradiction: {s['v5_1']['context_contradiction']}",
        "",
        "### Event type",
        "",
        "| event_type | N | v5 valid | v5.1 valid | v5 HQ | v5.1 HQ |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for event_type, m in s["by_event_type"].items():
        lines.append(f"| {event_type} | {m['N']} | {m['v5_valid']} | {m['v5_1_valid']} | {m['v5_high_quality']} | {m['v5_1_high_quality']} |")
    lines += [
        "",
        "## 2. emergence / recap 전수 audit",
        "",
        f"- v5.1 emergence==1: {cat_counts['A_v5_1_emergence_1']}",
        f"- v5 emergence 1 -> v5.1 emergence 2: {cat_counts['B_v5_e1_to_v5_1_e2']}",
        f"- v5 or v5.1 recap_failure true: {cat_counts['C_any_recap_failure']}",
        f"- random MEMORY emergence==2 samples: {cat_counts['D_random_MEMORY_CONTINUATION_v5_1_emergence_2']}",
        f"- random PERSONA emergence==2 samples: {cat_counts['D_random_PERSONA_EVENT_v5_1_emergence_2']}",
        "",
        "## 3. recap 판정 불일치 사례",
        "",
        f"- reason/numeric mismatch count: {len(mismatches)}",
    ]
    for row in mismatches[:20]:
        lines.append(f"- `{key(row)}` emergence={q51(row).get('emergence')} recap={q51(row).get('recap_failure')} reason={q51(row).get('reason')}")
    lines += [
        "",
        "## 4. trigger worry leakage 전체 통계",
        "",
        "| event_type | total | leakage count | leakage rate | rewrite count |",
        "|---|---:|---:|---:|---:|",
    ]
    for event_type, m in leak_by_type.items():
        lines.append(f"| {event_type} | {m['total']} | {m['leakage_count']} | {m['leakage_rate']} | {m['rewrite_count']} |")
    lines += ["", f"- leakage judge failed: {len(leakage_failed)}", "", "## 5. 대표 leakage 사례", ""]
    for row in high_leak:
        lines.append(f"- `{row['sample_id']}` {row['event_type']} severity={row['leakage_severity']} rewrite={row['needs_trigger_rewrite']}")
        lines.append(f"  - Trigger: {row['trigger']}")
        lines.append(f"  - Leaked: {row['leaked_elements']}")
        lines.append(f"  - Event-only rewrite: {row['event_only_rewrite']}")
        lines.append(f"  - Reason: {row['reason']}")
    lines += [
        "",
        "## 6. judge prompt에서 수정할 부분",
        "",
        "- v5.1의 persona grounding 수정은 유지한다.",
        "- emergence 정의에 'persona-specific함과 emergence는 별개'라는 경고를 더 강하게 추가한다.",
        "- emergence=2는 Trigger 이후 새롭게 형성된 psychological state/trade-off/fear/implication/decision pressure/self-doubt/consequence가 있어야 한다고 명시한다.",
        "- reason에 recap/반복/재표현이라고 쓰면서 recap_failure=false 또는 emergence=2를 주지 않도록 consistency instruction을 추가한다.",
        "- post-check로 강제 보정하기보다는 prompt에서 emergence=1과 recap_failure=false가 가능한 조건을 명확히 한다.",
        "",
        "## 7. trigger generator prompt에서 수정할 부분",
        "",
        "- Trigger는 EVENT / CHANGE / REQUEST / OPPORTUNITY / CONSTRAINT까지만 쓰도록 제한한다.",
        "- '고민된다', '판단이 서지 않는다', '마음이 조급하다', '걱정된다', '망설여진다' 같은 현재 worry 표현을 Trigger에서 금지한다.",
        "- open_tension은 event_trace에는 남길 수 있지만 trigger text에는 사용자의 심리 상태가 아니라 외부 조건으로만 표현한다.",
        "- 예: '부모님 여행과 친구 여행 일정이 겹쳐 어떻게 조율할지 고민이다' 대신 '부모님 여행이 잡힌 주말에 친구들이 1박 2일 여행을 제안했다'.",
        "",
        "## 8. v5.2 필요 여부",
        "",
        "v5.2 judge는 필요하다. 다만 전체 재평가 전에 emergence/recap prompt만 국소 수정하고 73건 중 audit subset으로 sanity check하는 순서가 적절하다.",
        "",
        "## 9. 데이터 재생성 필요 여부",
        "",
        "Trigger worry leakage가 높은 비율이면 데이터 재생성이 필요하다. 특히 needs_trigger_rewrite=true trigger는 Event -> Worry progression 평가를 오염시키므로 generator prompt 수정 후 재생성 대상이다.",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(path, "\n".join(lines) + "\n")


def main():
    args = parse_args()
    rows = read_jsonl(args.input)
    expected = {
        "v5": {"valid": 60, "high_quality": 22, "unsupported_major_fact": 7, "recap_failure": 4, "generic_worry_failure": 3, "context_contradiction": 1},
        "v5_1": {"valid": 72, "high_quality": 63, "unsupported_major_fact": 0, "recap_failure": 1, "generic_worry_failure": 0, "context_contradiction": 0},
    }
    got = stats(rows)
    if any(got[v][k] != expected[v][k] for v in expected for k in expected[v]):
        raise RuntimeError(f"stats mismatch: {got}")
    em = emergence_audit(rows, args.seed)
    write_jsonl(args.emergence_audit, em)
    leakage, failed = leakage_audit(rows, args)
    write_report(args.report, rows, em, leakage, failed)
    summary = {
        "stats_reproduced": True,
        "emergence_audit_rows": len(em),
        "leakage_rows": len(leakage),
        "leakage_by_event_type": {t: {"total": len([x for x in leakage if x.get("event_type") == t]), "leakage": sum(x["trigger_worry_leakage"] for x in leakage if x.get("event_type") == t)} for t in sorted({x.get("event_type") for x in leakage})},
        "leakage_failed": len(failed),
        "report": str(args.report),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
