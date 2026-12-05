#!/usr/bin/env python3
"""Repair all 24 leaky triggers, regenerate C, and compare repaired v5.1/v5.2."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[2]
AI_ROOT = PIPELINE_ROOT.parent
V51_CODE = PIPELINE_ROOT / "future_worry/exp/future_worry_rejudge_v5_1"
V52_CODE = PIPELINE_ROOT / "future_worry/future_worry_rejudge_v5_2"
sys.path[:0] = [str(PIPELINE_ROOT), str(PIPELINE_ROOT / "future_worry/context_composition_generation"), str(HERE), str(V51_CODE), str(V52_CODE)]

from common.ollama_inference import OllamaTextGenerator
from run_composition_generation_pilot import atomic_text, fill_prompt, prompt_hash, read_jsonl, write_jsonl
import run_event_only_trigger_repair_pilot as repair
import run_future_worry_rejudge_v5_1 as v51
import run_future_worry_rejudge_v5_2 as v52


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=Path("results/future_worry_rejudged_v5_1.jsonl"))
    p.add_argument("--leakage-audit", type=Path, default=Path("results/future_worry_v5_1_trigger_leakage_audit.jsonl"))
    p.add_argument("--emergence-flip-review", type=Path, default=Path("results/future_worry_v5_1_event_only_trigger_repair/emergence_flip_manual_review.jsonl"))
    p.add_argument("--output-dir", type=Path, default=Path("results/future_worry_v5_2_leaky24_event_only_repair"))
    p.add_argument("--human-dir", type=Path, default=Path("human_review/future_worry_v5_2_leaky24"))
    p.add_argument("--model", default="gemma4:26b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--temperature", type=float, default=0.9)
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def model(args):
    return OllamaTextGenerator({"name_or_path": args.model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})


def key(row, fallback=0):
    return str(row.get("sample_id") or row.get("event_id") or row.get("pair_id") or fallback)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        atomic_text(path, "")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def q_old(row):
    q = row.get("old_worry_quality_v5_1")
    return q if isinstance(q, dict) else {}


def q51(row):
    q = row.get("worry_quality_v5_1_repaired")
    return q if isinstance(q, dict) else {}


def q52(row):
    q = row.get("worry_quality_v5_2_repaired")
    return q if isinstance(q, dict) else {}


def select_leaky(rows_by_key, leakage_rows):
    selected = [x for x in leakage_rows if x.get("trigger_worry_leakage") and x.get("sample_id") in rows_by_key]
    selected.sort(key=lambda x: (str(x.get("event_type")), str(x.get("sample_id"))))
    if len(selected) != 24:
        raise RuntimeError(f"expected 24 leaky rows, got {len(selected)}")
    return selected


def judge_v51(rows, path, gen, args):
    prompt = V51_CODE / "worry_judge_v5_1_prompt.md"
    jid = f"leaky24_repaired_worry_judge_v5_1:{prompt_hash(prompt)}:{args.model}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("worry_quality_v5_1_repaired", {}).get("judge_identity") == jid:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, row in enumerate(rows):
        sid = row["sample_id"]
        if sid in cache:
            continue
        q = fill_prompt(prompt, {"persona_summary": row.get("persona_summary") or "", "context_a": row.get("context_a") or "", "context_b": row.get("context_b") or "", "event_type": row.get("event_type") or "UNKNOWN", "trigger": row.get("new_trigger") or row.get("trigger") or "", "current_worry": row.get("new_current_worry") or ""})
        qual = v51.parse_quality(gen.generate(q, max_new_tokens=600, temperature=0, seed=args.seed + 810000 + i), str(row.get("event_type") or "UNKNOWN"))
        qual["judge_model"] = args.model
        qual["judge_identity"] = jid
        out = {**row, "worry_quality_v5_1_repaired": qual}
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        cache[sid] = out
        print(f"[REPAIRED V5.1 {len(cache)}/{len(rows)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in rows if x["sample_id"] in cache]


def judge_v52(rows, path, gen, args):
    prompt = V52_CODE / "worry_judge_v5_2_prompt.md"
    jid = f"leaky24_repaired_worry_judge_v5_2:{prompt_hash(prompt)}:{args.model}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("worry_quality_v5_2_repaired", {}).get("judge_identity") == jid:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, row in enumerate(rows):
        sid = row["sample_id"]
        if sid in cache:
            continue
        q = fill_prompt(prompt, {"persona_summary": row.get("persona_summary") or "", "context_a": row.get("context_a") or "", "context_b": row.get("context_b") or "", "event_type": row.get("event_type") or "UNKNOWN", "trigger": row.get("new_trigger") or row.get("trigger") or "", "current_worry": row.get("new_current_worry") or ""})
        qual = v52.parse_quality(gen.generate(q, max_new_tokens=600, temperature=0, seed=args.seed + 820000 + i), str(row.get("event_type") or "UNKNOWN"))
        qual["judge_model"] = args.model
        qual["judge_identity"] = jid
        out = {**row, "worry_quality_v5_2_repaired": qual}
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        cache[sid] = out
        print(f"[REPAIRED V5.2 {len(cache)}/{len(rows)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in rows if x["sample_id"] in cache]


def regression_v52(rows_by_key, path, gen, args):
    flips = read_jsonl(args.emergence_flip_review)
    prompt = V52_CODE / "worry_judge_v5_2_prompt.md"
    jid = f"regression9_worry_judge_v5_2:{prompt_hash(prompt)}:{args.model}"
    cache = {}
    if args.resume and path.exists():
        for row in read_jsonl(path):
            if row.get("worry_quality_v5_2", {}).get("judge_identity") == jid:
                cache[row["sample_id"]] = row
    if not args.resume:
        write_jsonl(path, [])
    for i, flip in enumerate(flips):
        sid = flip["sample_id"]
        if sid in cache:
            continue
        old = rows_by_key[sid]
        q = fill_prompt(prompt, {"persona_summary": old.get("persona_summary") or "", "context_a": old.get("context_a") or "", "context_b": old.get("context_b") or "", "event_type": old.get("event_type") or "UNKNOWN", "trigger": old.get("trigger") or "", "current_worry": old.get("current_worry") or ""})
        qual = v52.parse_quality(gen.generate(q, max_new_tokens=600, temperature=0, seed=args.seed + 830000 + i), str(old.get("event_type") or "UNKNOWN"))
        qual["judge_model"] = args.model
        qual["judge_identity"] = jid
        out = {**flip, "worry_quality_v5_2": qual}
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        cache[sid] = out
        print(f"[REGRESSION V5.2 {len(cache)}/{len(flips)}] {sid}", flush=True)
    return [cache[x["sample_id"]] for x in flips if x["sample_id"] in cache]


def summarize(rows):
    by_type = {}
    for event_type in sorted({r.get("event_type") for r in rows}):
        g = [r for r in rows if r.get("event_type") == event_type]
        by_type[event_type] = {}
        for label, getter in (("v5_1", q51), ("v5_2", q52)):
            by_type[event_type][label] = {"N": len(g), "valid": sum(bool(getter(r).get("overall_valid")) for r in g), "HQ": sum(bool(getter(r).get("high_quality_worry")) for r in g), "emergence": dict(Counter(getter(r).get("emergence") for r in g)), "recap": sum(bool(getter(r).get("recap_failure")) for r in g)}
    return {
        "N": len(rows),
        "v5_1": {"valid": sum(bool(q51(r).get("overall_valid")) for r in rows), "HQ": sum(bool(q51(r).get("high_quality_worry")) for r in rows), "emergence": dict(Counter(q51(r).get("emergence") for r in rows)), "recap": sum(bool(q51(r).get("recap_failure")) for r in rows)},
        "v5_2": {"valid": sum(bool(q52(r).get("overall_valid")) for r in rows), "HQ": sum(bool(q52(r).get("high_quality_worry")) for r in rows), "emergence": dict(Counter(q52(r).get("emergence") for r in rows)), "recap": sum(bool(q52(r).get("recap_failure")) for r in rows), "inconsistency": sum(bool(q52(r).get("consistency_inconsistencies")) for r in rows)},
        "by_event_type": by_type,
    }


def comparison_rows(rows):
    out = []
    for r in rows:
        old, rq51, rq52 = q_old(r), q51(r), q52(r)
        out.append({
            "sample_id": r["sample_id"],
            "event_type": r.get("event_type"),
            "old_trigger": r.get("old_trigger"),
            "repaired_trigger": r.get("new_trigger") or r.get("trigger"),
            "old_current_worry": r.get("old_current_worry"),
            "repaired_current_worry": r.get("new_current_worry"),
            "old_trigger_leakage": bool((r.get("old_trigger_leakage") or {}).get("trigger_worry_leakage")),
            "repaired_trigger_leakage": bool((r.get("new_trigger_leakage") or {}).get("trigger_worry_leakage")),
            "old_v5_1_emergence": old.get("emergence"),
            "repaired_v5_1_emergence": rq51.get("emergence"),
            "repaired_v5_2_emergence": rq52.get("emergence"),
            "old_v5_1_recap": old.get("recap_failure"),
            "repaired_v5_1_recap": rq51.get("recap_failure"),
            "repaired_v5_2_recap": rq52.get("recap_failure"),
            "old_valid": old.get("overall_valid"),
            "repaired_v5_2_valid": rq52.get("overall_valid"),
            "old_HQ": old.get("high_quality_worry"),
            "repaired_v5_2_HQ": rq52.get("high_quality_worry"),
            "v5_1_reason_repaired": rq51.get("reason"),
            "v5_2_reason_repaired": rq52.get("reason"),
        })
    return out


def human_artifacts(rows, human_dir, seed):
    human_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    shuffled = list(rows)
    rng.shuffle(shuffled)
    blind, key_rows = [], []
    for i, r in enumerate(shuffled, 1):
        aid = f"FW52-{i:03d}-{hashlib.sha1(r['sample_id'].encode()).hexdigest()[:8]}"
        blind.append({"annotation_id": aid, "event_type": r.get("event_type"), "persona_summary": r.get("persona_summary"), "context_a": r.get("context_a"), "context_b": r.get("context_b"), "trigger": r.get("new_trigger") or r.get("trigger"), "current_worry": r.get("new_current_worry"), "human_overall_valid": "", "human_emergence": "", "human_recap_failure": "", "human_persona_grounding": "", "human_trigger_connection": "", "human_naturalness": "", "human_notes": ""})
        key_rows.append({"annotation_id": aid, "sample_id": r["sample_id"], "event_type": r.get("event_type"), "old_trigger_leakage": bool((r.get("old_trigger_leakage") or {}).get("trigger_worry_leakage")), "repaired_trigger_leakage": bool((r.get("new_trigger_leakage") or {}).get("trigger_worry_leakage")), "old_v5_1_emergence": q_old(r).get("emergence"), "repaired_v5_1_emergence": q51(r).get("emergence"), "repaired_v5_2_emergence": q52(r).get("emergence"), "repaired_v5_1_valid": q51(r).get("overall_valid"), "repaired_v5_2_valid": q52(r).get("overall_valid")})
    write_csv(human_dir / "future_worry_v5_2_leaky24_blind.csv", blind)
    write_jsonl(human_dir / "future_worry_v5_2_leaky24_blind.jsonl", blind)
    write_csv(human_dir / "future_worry_v5_2_leaky24_key.csv", key_rows)
    return {"blind_csv": str(human_dir / "future_worry_v5_2_leaky24_blind.csv"), "blind_jsonl": str(human_dir / "future_worry_v5_2_leaky24_blind.jsonl"), "key_csv": str(human_dir / "future_worry_v5_2_leaky24_key.csv"), "sample_count": len(blind)}


def write_rubric(path):
    atomic_text(path, """# Future Worry v5.2 Human Annotation Rubric

Annotate the blind repaired 24 samples only. Do not inspect judge outputs before annotation.

Trigger = what happened.
Current Worry = what this event means to this person.

## human_emergence

0: Current Worry mostly repeats the Trigger. No meaningful new interpretation, consequence, trade-off, or self-doubt.

1: Current Worry adds feeling/detail, but the core worry structure was already present in the Trigger.

2: Current Worry creates a meaningful psychological consequence after the event: new fear, implication, self-doubt, relationship meaning, goal conflict, or decision pressure not already spelled out by the Trigger.

## human_recap_failure

true when C's core content is mostly a restatement of Trigger/Context, with little meaningful new psychological state.

## human_persona_grounding

2 concretely grounded in persona/history. 1 some personal context. 0 generic reaction.

## human_trigger_connection

2 clearly arises because of Trigger. 1 related but weak. 0 mostly unrelated.

## human_naturalness

2 real user's chat utterance. 1 usable but synthetic. 0 unnatural/stiched.

## human_overall_valid

true if the worry is a natural next worry after the trigger, has at least some grounding, and is not mostly recap/generic/contradictory.
""")


def write_analysis_script(path):
    atomic_text(path, '''#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json
from collections import Counter
from pathlib import Path
def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))
def fbool(x):
    s=str(x).strip().lower()
    if s in ("true","1","yes","y"): return True
    if s in ("false","0","no","n"): return False
    return None
def fint(x):
    try: return int(str(x).strip())
    except Exception: return None
def weighted_kappa(pairs):
    n=len(pairs)
    if not n: return None
    obs=sum(((a-b)**2)/4 for a,b in pairs)/n
    ca,cb=Counter(a for a,_ in pairs),Counter(b for _,b in pairs)
    exp=sum((ca[a]/n)*(cb[b]/n)*(((a-b)**2)/4) for a in (0,1,2) for b in (0,1,2))
    return 1-obs/exp if exp else (1.0 if obs==0 else 0.0)
def binary_metrics(pairs):
    tp=sum(a is True and b is True for a,b in pairs); tn=sum(a is False and b is False for a,b in pairs)
    fp=sum(a is False and b is True for a,b in pairs); fn=sum(a is True and b is False for a,b in pairs); n=tp+tn+fp+fn
    p=tp/(tp+fp) if tp+fp else None; r=tp/(tp+fn) if tp+fn else None; f=2*p*r/(p+r) if p is not None and r is not None and p+r else None
    return {"N":n,"tp":tp,"tn":tn,"fp":fp,"fn":fn,"accuracy":(tp+tn)/n if n else None,"precision":p,"recall":r,"f1":f}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--annotations",required=True); ap.add_argument("--key",required=True); args=ap.parse_args()
    anns={r["annotation_id"]:r for r in read_csv(args.annotations)}; keys=read_csv(args.key); out={}
    for col in ("old_v5_1_emergence","repaired_v5_1_emergence","repaired_v5_2_emergence"):
        pairs=[(fint(anns.get(k["annotation_id"],{}).get("human_emergence")),fint(k.get(col))) for k in keys]
        pairs=[p for p in pairs if p[0] is not None and p[1] is not None]
        out[col]={"exact_agreement":sum(a==b for a,b in pairs)/len(pairs) if pairs else None,"weighted_kappa":weighted_kappa(pairs),"confusion":dict(Counter(pairs))}
    for col in ("repaired_v5_1_valid","repaired_v5_2_valid"):
        pairs=[(fbool(anns.get(k["annotation_id"],{}).get("human_overall_valid")),fbool(k.get(col))) for k in keys]
        out[col]=binary_metrics([p for p in pairs if p[0] is not None and p[1] is not None])
    print(json.dumps(out,ensure_ascii=False,indent=2,default=str))
if __name__=="__main__": main()
''')


def write_report(path, summary, comparisons, regression, leakage_stats, human):
    lines = ["# Future Worry v5.2 Leaky-24 Event-only Repair", "", "## 1. v5.2 scope", "", "v5.1 grounding/persona changes are preserved. v5.2 only tightens emergence/recap interpretation and records score/boolean consistency flags.", "", "## 2. Repaired trigger leakage", "", f"- N: {leakage_stats['N']}", f"- leakage count: {leakage_stats['leakage_count']}", f"- leakage rate: {leakage_stats['leakage_rate']}", "", "| event_type | N | leakage count | leakage rate |", "|---|---:|---:|---:|"]
    for event_type, m in leakage_stats["by_event_type"].items():
        lines.append(f"| {event_type} | {m['N']} | {m['leakage_count']} | {m['leakage_rate']} |")
    lines += ["", "## 3. v5.1 vs v5.2 on repaired 24", "", "| metric | repaired v5.1 | repaired v5.2 |", "|---|---:|---:|", f"| valid | {summary['v5_1']['valid']}/{summary['N']} | {summary['v5_2']['valid']}/{summary['N']} |", f"| high quality | {summary['v5_1']['HQ']}/{summary['N']} | {summary['v5_2']['HQ']}/{summary['N']} |", f"| recap_failure | {summary['v5_1']['recap']} | {summary['v5_2']['recap']} |", f"| consistency inconsistency | - | {summary['v5_2']['inconsistency']} |", "", "### Emergence distribution", "", f"- repaired v5.1: {summary['v5_1']['emergence']}", f"- repaired v5.2: {summary['v5_2']['emergence']}", "", "## 4. Event type comparison", "", "| event_type | judge | N | valid | HQ | emergence | recap |", "|---|---|---:|---:|---:|---|---:|"]
    for event_type, data in summary["by_event_type"].items():
        for judge, m in data.items():
            lines.append(f"| {event_type} | {judge} | {m['N']} | {m['valid']} | {m['HQ']} | {m['emergence']} | {m['recap']} |")
    lines += ["", "## 5. Regression 9", "", f"- emergence=1 restored: {sum(r.get('worry_quality_v5_2', {}).get('emergence') == 1 for r in regression)}/9", f"- emergence=2 remained: {sum(r.get('worry_quality_v5_2', {}).get('emergence') == 2 for r in regression)}/9", "", "| sample_id | leakage | manual | v5.2 emergence | v5.2 recap | reason |", "|---|---:|---:|---:|---:|---|"]
    for r in regression:
        q = r.get("worry_quality_v5_2", {})
        lines.append(f"| `{r['sample_id']}` | {r.get('trigger_worry_leakage')} | {r.get('manual_emergence_recommendation')} | {q.get('emergence')} | {q.get('recap_failure')} | {str(q.get('reason') or '')[:220]} |")
    lines += ["", "## 6. Ambiguous / changed cases", ""]
    weird = [r for r in comparisons if r["old_v5_1_emergence"] != r["repaired_v5_2_emergence"] or r["repaired_v5_2_emergence"] == 1 or r["repaired_v5_2_recap"]]
    for r in weird[:12]:
        lines += [f"### {r['sample_id']}", "", f"- event_type: {r['event_type']}", f"- old trigger: {r['old_trigger']}", f"- repaired trigger: {r['repaired_trigger']}", f"- repaired C: {r['repaired_current_worry']}", f"- old E/recap/HQ: {r['old_v5_1_emergence']} / {r['old_v5_1_recap']} / {r['old_HQ']}", f"- repaired v5.2 E/recap/HQ: {r['repaired_v5_2_emergence']} / {r['repaired_v5_2_recap']} / {r['repaired_v5_2_HQ']}", f"- v5.2 reason: {r['v5_2_reason_repaired']}", ""]
    lines += ["## 7. Human calibration artifacts", "", f"- Blind CSV: `{human['blind_csv']}`", f"- Blind JSONL: `{human['blind_jsonl']}`", f"- Key CSV: `{human['key_csv']}`", "", "## 8. Decision", "", "Judge pass-rate movement is not the goal. Human calibration should verify whether v5.2 lowers obvious recap while preserving real emergence under event-only triggers."]
    atomic_text(path, "\n".join(lines) + "\n")


def main():
    args = parse_args()
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    source_rows = read_jsonl(args.input)
    rows_by_key = {key(r, i): r for i, r in enumerate(source_rows)}
    leakage_rows = read_jsonl(args.leakage_audit)
    selected = select_leaky(rows_by_key, leakage_rows)
    write_jsonl(out / "selected_leaky24.jsonl", selected)
    gen = model(args)
    repaired_triggers = repair.run_event_only_generation(selected, rows_by_key, out / "repaired_event_only_triggers.jsonl", gen, args)
    repaired_trigger_judged = repair.judge_repaired_triggers(repaired_triggers, out / "repaired_trigger_leakage_judgments.jsonl", gen, args)
    leakage_stats = {"N": len(repaired_trigger_judged), "leakage_count": sum(bool((r.get("new_trigger_leakage") or {}).get("trigger_worry_leakage")) for r in repaired_trigger_judged), "severity": dict(Counter((r.get("new_trigger_leakage") or {}).get("leakage_severity") for r in repaired_trigger_judged)), "by_event_type": {}}
    leakage_stats["leakage_rate"] = leakage_stats["leakage_count"] / leakage_stats["N"] if leakage_stats["N"] else None
    for event_type in sorted({r.get("event_type") for r in repaired_trigger_judged}):
        g = [r for r in repaired_trigger_judged if r.get("event_type") == event_type]
        c = sum(bool((r.get("new_trigger_leakage") or {}).get("trigger_worry_leakage")) for r in g)
        leakage_stats["by_event_type"][event_type] = {"N": len(g), "leakage_count": c, "leakage_rate": c / len(g) if g else None}
    write_jsonl(out / "repaired_trigger_leakage_failures.jsonl", [r for r in repaired_trigger_judged if (r.get("new_trigger_leakage") or {}).get("trigger_worry_leakage")])
    repaired_worries = repair.generate_repaired_worries(repaired_trigger_judged, out / "repaired_current_worries.jsonl", gen, args)
    judged51 = judge_v51(repaired_worries, out / "repaired_current_worry_v5_1_judgments.jsonl", gen, args)
    judged52 = judge_v52(judged51, out / "repaired_current_worry_v5_2_judgments.jsonl", gen, args)
    write_jsonl(out / "repaired24_final.jsonl", judged52)
    comparisons = comparison_rows(judged52)
    write_jsonl(out / "old_vs_repaired_comparison.jsonl", comparisons)
    regression = regression_v52(rows_by_key, out / "regression9_v5_2_judgments.jsonl", gen, args)
    summary = summarize(judged52)
    atomic_text(out / "summary.json", json.dumps({"summary": summary, "leakage_stats": leakage_stats}, ensure_ascii=False, indent=2))
    human = human_artifacts(judged52, args.human_dir, args.seed + 99)
    write_rubric(args.human_dir / "future_worry_v5_2_annotation_rubric.md")
    write_analysis_script(args.human_dir / "analyze_human_vs_judges.py")
    write_report(out / "future_worry_v5_2_leaky24_repair_report.md", summary, comparisons, regression, leakage_stats, human)
    print(json.dumps({"selected_leaky": len(selected), "repaired_trigger_leakage": leakage_stats, "summary": summary, "regression_emergence_1_restored": sum(r.get("worry_quality_v5_2", {}).get("emergence") == 1 for r in regression), "human": human, "report": str(out / "future_worry_v5_2_leaky24_repair_report.md")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
