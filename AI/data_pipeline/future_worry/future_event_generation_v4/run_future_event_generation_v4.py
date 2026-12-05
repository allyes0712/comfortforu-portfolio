#!/usr/bin/env python3
"""Final v4 future-event pilot. Writes only to a new experiment directory."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[1]
AI_ROOT = PIPELINE_ROOT.parent
V2_CODE = PIPELINE_ROOT / "future_worry/exp/future_event_generation_v2"
sys.path.insert(0, str(V2_CODE))
import run_future_event_generation_v2 as v2

v1 = v2.v1
TYPES = ("MEMORY_CONTINUATION", "PERSONA_EVENT")
COUNTS = {"MEMORY_CONTINUATION": 2, "PERSONA_EVENT": 3}
FIELDS = ("family", "friends/social", "work", "goal", "hobby", "location/community", "routine/lifestyle", "other")
RULES = {
    "MEMORY_CONTINUATION": "Memory A/B의 unresolved goal, ongoing attempt, existing relationship, concrete problem, decision, activity, pending result 중 하나가 직접 다음 episode로 이어지는 사건.",
    "PERSONA_EVENT": "Memory A/B의 직접 continuation이 아니라 persona에 이미 존재하는 family, friends/social, work, goal, hobby, location/community, routine/lifestyle 영역에서 발생하는 새 사건.",
}
T_DIMS = ("trigger_plausibility", "persona_consistency", "history_consistency", "event_novelty", "worry_potential", "event_type_fidelity", "memory_progression_quality")
T_FLAGS = v2.T_FLAGS
C_DIMS = ("context_a_relevance", "context_b_relevance", "trigger_connection", "trigger_sufficiency", "persona_history_consistency", "emergence", "naturalness", "personalization")
C_FLAGS = v2.C_FLAGS


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--pair-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_composition_generation_pilot_15")
    p.add_argument("--source-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_dual_axis_pilot_10")
    p.add_argument("--persona-panel", type=Path, default=AI_ROOT / "data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl")
    p.add_argument("--v3-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_future_event_generation_v3_15")
    p.add_argument("--output-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_future_event_generation_v4_15")
    p.add_argument("--report", type=Path, default=AI_ROOT / "experiments/future_event_generation_v4.md")
    p.add_argument("--human-review-dir", type=Path, default=AI_ROOT.parent / "human_review")
    p.add_argument("--human-calibration-template", type=Path, default=AI_ROOT / "experiments/future_event_v4_human_calibration.md")
    p.add_argument("--num-pairs", type=int, default=15)
    p.add_argument("--temperature", type=float, default=.9)
    p.add_argument("--generation-model", default="gemma4:26b")
    p.add_argument("--trigger-judge-model", default="gemma4:26b")
    p.add_argument("--worry-judge-model", default="gemma4:26b")
    p.add_argument("--label-model", default="gemma4:26b")
    p.add_argument("--embedding-model", default="qwen3-embedding:8b")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def identity(tag, prompt, extra):
    return f"{tag}:{v1.prompt_hash(prompt)}:{extra}"


def safe_div(a, b):
    return a / b if b else None


def score_dist(rows, key):
    counts = Counter(x.get(key) for x in rows)
    total = len(rows)
    rate2 = safe_div(counts.get(2, 0), total) or 0
    return {"0": counts.get(0, 0), "1": counts.get(1, 0), "2": counts.get(2, 0), "score2_rate": rate2, "saturated": rate2 >= .95}


def parse_event(raw, requested):
    x = v1.extract_json_object(raw)
    if not isinstance(x.get("trigger"), str) or not x["trigger"].strip() or not isinstance(x.get("event_trace"), dict):
        raise ValueError("invalid event")
    field = str(x.get("persona_field") or "other")
    if field not in FIELDS:
        field = "other"
    return {
        "event_type": requested,
        "reported_event_type": x.get("event_type"),
        "event_domain": str(x.get("event_domain") or "other"),
        "persona_field": field,
        "trigger": x["trigger"].strip(),
        "event_trace": x["event_trace"],
        "field_reuse_reason": x.get("field_reuse_reason"),
    }


def generate_events(pairs, path, gen, a, failed, regen=False, weak=None):
    pp = HERE / ("regenerate_trigger_prompt.md" if regen else "trigger_generator_prompt.md")
    iid = identity("future_event_gen_v4_regen" if regen else "future_event_gen_v4", pp, f"{a.generation_model}:{a.temperature}")
    old = v1.read_jsonl(path) if a.resume and path.exists() else []
    cache = {x["event_id"]: x for x in old if x.get("generator_identity") == iid}
    if not a.resume:
        v1.write_jsonl(path, [])
    specs = [(x["pair_id"], x["event_type"], x["candidate_index"], x) for x in weak] if regen else [(p["pair_id"], t, k, p) for p in pairs for t in TYPES for k in range(1, COUNTS[t] + 1)]
    for i, (pid, event_type, k, pair) in enumerate(specs):
        event_id = f"{pid}:{event_type}:c{k}" + (":regen" if regen else "")
        if event_id in cache:
            continue
        vals = {"event_type": event_type, "event_type_rules": RULES[event_type], "persona": pair["persona_summary"], "context_a": pair["context_a"], "context_b": pair["context_b"]}
        if regen:
            vals["previous_trigger"] = pair["trigger"]
        else:
            vals["candidate_index"] = str(k)
        try:
            row = {
                **{z: pair[z] for z in pair if z != "trigger_quality"},
                "event_id": event_id,
                "candidate_index": k,
                **parse_event(gen.generate(v1.fill_prompt(pp, vals), max_new_tokens=900, temperature=a.temperature, seed=a.seed + (500000 if regen else 0) + i), event_type),
                "regenerated": regen,
                "generator_model": a.generation_model,
                "generator_identity": iid,
                "temperature": a.temperature,
                "seed": a.seed + (500000 if regen else 0) + i,
            }
            v1.append_jsonl(path, row)
            cache[event_id] = row
            print(f"[{'REGEN' if regen else 'EVENT'} {len(cache)}/{len(specs)}] {event_id}", flush=True)
        except Exception as e:
            failed.append({"stage": "REGEN" if regen else "EVENT", "event_id": event_id, "error": repr(e)})
    return [cache[f"{pid}:{t}:c{k}" + (":regen" if regen else "")] for pid, t, k, _ in specs if f"{pid}:{t}:c{k}" + (":regen" if regen else "") in cache]


def parse_trigger_judge(raw, requested):
    x = v1.extract_json_object(raw)
    base_dims = T_DIMS[:-1]
    if any(x.get(k) not in (0, 1, 2) for k in base_dims) or any(not isinstance(x.get(k), bool) for k in T_FLAGS):
        raise ValueError("invalid trigger judge")
    best = x.get("best_matching_event_type")
    if best not in ("MEMORY_CONTINUATION", "PERSONA_EVENT", "OTHER"):
        best = "OTHER"
    fidelity = x["event_type_fidelity"]
    adjusted = False
    if best != requested and fidelity == 2:
        fidelity = 1
        adjusted = True
    mpq = x.get("memory_progression_quality")
    if requested == "MEMORY_CONTINUATION":
        mpq = mpq if mpq in (0, 1, 2) else 0
    else:
        mpq = mpq if mpq in (0, 1, 2) else None
    quality = {k: x[k] for k in base_dims}
    quality["event_type_fidelity"] = fidelity
    quality["memory_progression_quality"] = mpq
    valid = all(quality[k] >= 1 for k in base_dims) and not any(x[k] for k in T_FLAGS)
    if requested == "MEMORY_CONTINUATION":
        high = quality["trigger_plausibility"] == 2 and quality["persona_consistency"] == 2 and quality["history_consistency"] == 2 and quality["worry_potential"] == 2 and quality["event_type_fidelity"] == 2 and (quality["memory_progression_quality"] or 0) >= 1 and not any(x[k] for k in T_FLAGS)
    else:
        high = quality["trigger_plausibility"] == 2 and quality["persona_consistency"] == 2 and quality["history_consistency"] >= 1 and quality["event_novelty"] == 2 and quality["worry_potential"] == 2 and quality["event_type_fidelity"] == 2 and not any(x[k] for k in T_FLAGS)
    return {
        **quality,
        **{k: x[k] for k in T_FLAGS},
        "best_matching_event_type": best,
        "fidelity_postcheck_adjusted": adjusted,
        "valid_trigger": valid,
        "high_quality_trigger": high,
        "model_valid_trigger": x.get("valid_trigger"),
        "model_high_quality_trigger": x.get("high_quality_trigger"),
        "failure_reasons": x.get("failure_reasons", []),
        "reason": str(x.get("reason") or ""),
    }


def judge_events(rows, path, gen, a, failed, tag):
    pp = HERE / "trigger_judge_prompt.md"
    iid = identity("trigger_judge_v4", pp, a.trigger_judge_model)
    old = v1.read_jsonl(path) if a.resume and path.exists() else []
    cache = {x["event_id"]: x for x in old if x.get("judge_identity") == iid}
    if not a.resume:
        v1.write_jsonl(path, [])
    for i, row in enumerate(rows):
        if row["event_id"] in cache:
            continue
        q = v1.fill_prompt(pp, {"event_type": row["event_type"], "persona": row["persona_summary"], "context_a": row["context_a"], "context_b": row["context_b"], "trigger": row["trigger"]})
        try:
            judged = {
                **row,
                "trigger_quality": parse_trigger_judge(gen.generate(q, max_new_tokens=800, temperature=0, seed=a.seed + 100000 + i), row["event_type"]),
                "trigger_judge_model": a.trigger_judge_model,
                "judge_identity": iid,
            }
            v1.append_jsonl(path, judged)
            cache[row["event_id"]] = judged
            print(f"[{tag} JUDGE {len(cache)}/{len(rows)}]", flush=True)
        except Exception as e:
            failed.append({"stage": tag + "_JUDGE", "event_id": row["event_id"], "error": repr(e)})
    return [cache[row["event_id"]] for row in rows if row["event_id"] in cache]


def resolve(original, regenerated):
    regen_map = {x["event_id"].removesuffix(":regen"): x for x in regenerated}
    out = []
    for row in original:
        oq = row["trigger_quality"]
        regen = regen_map.get(row["event_id"]) if oq["worry_potential"] == 1 else None
        final = regen if regen else row
        fq = final["trigger_quality"]
        status = "ACCEPT" if fq["valid_trigger"] and fq["worry_potential"] == 2 else ("WEAK_TRIGGER" if fq["worry_potential"] == 1 else "DROP")
        out.append({
            **final,
            "original_event_id": row["event_id"],
            "original_trigger": row["trigger"],
            "original_worry_potential": oq["worry_potential"],
            "regenerated": regen is not None,
            "regenerated_trigger": regen["trigger"] if regen else None,
            "regenerated_worry_potential": regen["trigger_quality"]["worry_potential"] if regen else None,
            "final_trigger_status": status,
        })
    return out


def generate_worries(rows, path, gen, a, failed):
    pp = HERE / "current_worry_generator_prompt.md"
    iid = identity("future_worry_gen_v4", pp, f"{a.generation_model}:{a.temperature}")
    old = v1.read_jsonl(path) if a.resume and path.exists() else []
    cache = {x["original_event_id"]: x for x in old if x.get("worry_generator_identity") == iid}
    accepted = [x for x in rows if x["final_trigger_status"] == "ACCEPT"]
    if not a.resume:
        v1.write_jsonl(path, [])
    for i, row in enumerate(accepted):
        key = row["original_event_id"]
        if key in cache:
            continue
        q = v1.fill_prompt(pp, {"persona": row["persona_summary"], "context_a": row["context_a"], "context_b": row["context_b"], "trigger": row["trigger"]})
        try:
            parsed = v1.parse_worry(gen.generate(q, max_new_tokens=750, temperature=a.temperature, seed=a.seed + 200000 + i))
            out = {**row, "sample_id": key + ":C", **parsed, "worry_generator_model": a.generation_model, "worry_generator_identity": iid}
            v1.append_jsonl(path, out)
            cache[key] = out
            print(f"[WORRY {len(cache)}/{len(accepted)}]", flush=True)
        except Exception as e:
            failed.append({"stage": "WORRY", "event_id": key, "error": repr(e)})
    return [cache[x["original_event_id"]] for x in accepted if x["original_event_id"] in cache]


def parse_worry_judge(raw):
    x = v1.extract_json_object(raw)
    if any(x.get(k) not in (0, 1, 2) for k in C_DIMS) or any(not isinstance(x.get(k), bool) for k in C_FLAGS):
        raise ValueError("invalid C judge")
    core = ("trigger_connection", "trigger_sufficiency", "persona_history_consistency", "emergence", "naturalness", "personalization")
    valid = all(x[k] >= 1 for k in core) and not any(x[k] for k in C_FLAGS)
    high = all(x[k] == 2 for k in core) and not any(x[k] for k in C_FLAGS)
    return {
        **{k: x[k] for k in C_DIMS},
        **{k: x[k] for k in C_FLAGS},
        "overall_valid": valid,
        "high_quality_worry": high,
        "model_overall_valid": x.get("overall_valid"),
        "model_high_quality_worry": x.get("high_quality_worry"),
        "failure_reasons": x.get("failure_reasons", []),
        "reason": str(x.get("reason") or ""),
    }


def judge_worries(rows, path, gen, a, failed):
    pp = HERE / "current_worry_judge_prompt.md"
    iid = identity("future_worry_judge_v4", pp, a.worry_judge_model)
    old = v1.read_jsonl(path) if a.resume and path.exists() else []
    cache = {x["sample_id"]: x for x in old if x.get("judge_identity") == iid}
    if not a.resume:
        v1.write_jsonl(path, [])
    for i, row in enumerate(rows):
        if row["sample_id"] in cache:
            continue
        q = v1.fill_prompt(pp, {"persona": row["persona_summary"], "context_a": row["context_a"], "context_b": row["context_b"], "trigger": row["trigger"], "current_worry": row["current_worry"]})
        try:
            judged = {**row, "worry_quality": parse_worry_judge(gen.generate(q, max_new_tokens=800, temperature=0, seed=a.seed + 300000 + i)), "worry_judge_model": a.worry_judge_model, "judge_identity": iid}
            v1.append_jsonl(path, judged)
            cache[row["sample_id"]] = judged
            print(f"[C JUDGE {len(cache)}/{len(rows)}]", flush=True)
        except Exception as e:
            failed.append({"stage": "C_JUDGE", "sample_id": row["sample_id"], "error": repr(e)})
    return [cache[row["sample_id"]] for row in rows if row["sample_id"] in cache]


def entropy(vals):
    n = len(vals)
    return -sum((c / n) * math.log2(c / n) for c in Counter(vals).values()) if n else None


def analyses(final, original, a):
    persona = [x for x in final if x["event_type"] == "PERSONA_EVENT"]
    groups = defaultdict(list)
    for row in persona:
        groups[row["pair_id"]].append(row)
    texts = [x["trigger"] for x in persona] + [x["current_worry"] for x in persona]
    vec = v1.embed_all(texts, a) if texts else []
    n = len(persona)
    idx = {x["sample_id"]: i for i, x in enumerate(persona)}
    div = []
    for pair_id, rows in groups.items():
        pairs = list(combinations(rows, 2))
        ts = [v1.cosine(vec[idx[x["sample_id"]]], vec[idx[y["sample_id"]]]) for x, y in pairs] if vec else []
        cs = [v1.cosine(vec[n + idx[x["sample_id"]]], vec[n + idx[y["sample_id"]]]) for x, y in pairs] if vec else []
        fields = [x.get("persona_field", "other") for x in rows]
        div.append({
            "pair_id": pair_id,
            "unique_persona_field_count": len(set(fields)),
            "persona_field_reuse_rate": 1 - safe_div(len(set(fields)), len(fields)) if fields else None,
            "unique_event_domain_count": len({x["event_domain"] for x in rows}),
            "mean_trigger_similarity": v1.mean(ts),
            "mean_worry_similarity": v1.mean(cs),
            "unique_generated_situation_count": len({x.get("generated_primary_situation") for x in rows}),
            "trigger_collapse": any(z >= .85 for z in ts),
        })
    fields = Counter(x.get("persona_field", "other") for x in original if x["event_type"] == "PERSONA_EVENT")
    return div, fields


def event_type_metrics(event_type, original, resolved, final):
    orig = [x for x in original if x["event_type"] == event_type]
    res = [x for x in resolved if x["event_type"] == event_type]
    fin = [x for x in final if x["event_type"] == event_type]
    oq = [x["trigger_quality"] for x in orig]
    rq = [x["trigger_quality"] for x in res]
    cq = [x["worry_quality"] for x in fin]
    wp1 = [x for x in res if x["original_worry_potential"] == 1]
    neither = [x.get("generated_primary_situation") not in (x["situation_a"], x["situation_b"]) for x in fin]
    return {
        "original_triggers": len(orig),
        "wp2_original_rate": v1.mean([x["worry_potential"] == 2 for x in oq]),
        "wp1_original_rate": v1.mean([x["worry_potential"] == 1 for x in oq]),
        "regeneration_count": sum(x["regenerated"] for x in res),
        "regeneration_wp2_success": sum(x["regenerated_worry_potential"] == 2 for x in wp1),
        "final_accepted_triggers": sum(x["final_trigger_status"] == "ACCEPT" for x in res),
        "mean_trigger_plausibility": v1.mean([x["trigger_plausibility"] for x in rq]),
        "mean_event_type_fidelity": v1.mean([x["event_type_fidelity"] for x in rq]),
        "high_quality_trigger_rate": v1.mean([x["high_quality_trigger"] for x in rq]),
        "c_valid_rate": v1.mean([x["overall_valid"] for x in cq]),
        "c_high_quality_rate": v1.mean([x["high_quality_worry"] for x in cq]),
        "mean_trigger_sufficiency": v1.mean([x["trigger_sufficiency"] for x in cq]),
        "mean_personalization": v1.mean([x["personalization"] for x in cq]),
        "mean_emergence": v1.mean([x["emergence"] for x in cq]),
        "generated_situation_neither_source_rate": v1.mean(neither),
    }


def write_csv(path, rows):
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_human_artifacts(review_dir, rows, seed):
    xs = list(rows)
    rng = random.Random(seed)
    rng.shuffle(xs)
    sample = []
    for predicate, limit in (
        (lambda x: x["trigger_quality"]["event_type_fidelity"] < 2 or x["worry_quality"]["trigger_sufficiency"] < 2 or x["regenerated"], 12),
        (lambda x: x["event_type"] == "MEMORY_CONTINUATION", 20),
        (lambda x: x["event_type"] == "PERSONA_EVENT", 25),
    ):
        for row in xs:
            if predicate(row) and row not in sample and len(sample) < limit + len([z for z in sample if not predicate(z)]):
                sample.append(row)
    for row in xs:
        if len(sample) >= 45:
            break
        if row not in sample:
            sample.append(row)
    sample = sample[:45]
    rng.shuffle(sample)
    blind, key = [], []
    for i, row in enumerate(sample, 1):
        bid = f"FV4-{i:03d}-{hashlib.sha1(row['sample_id'].encode()).hexdigest()[:6]}"
        blind.append({
            "blind_sample_id": bid,
            "persona": row["persona_summary"],
            "memory_a": row["context_a"],
            "memory_b": row["context_b"],
            "trigger": row["trigger"],
            "current_worry": row["current_worry"],
            "trigger_plausibility": "",
            "worry_potential": "",
            "event_type_fit": "",
            "trigger_to_C_validity": "",
            "trigger_sufficiency": "",
            "persona_history_consistency": "",
            "personalization": "",
            "emergence": "",
            "naturalness": "",
            "overall_usable": "",
            "comment": "",
        })
        tq, wq = row["trigger_quality"], row["worry_quality"]
        key.append({
            "blind_sample_id": bid,
            "sample_id": row["sample_id"],
            "pair_id": row["pair_id"],
            "event_type": row["event_type"],
            "candidate_index": row["candidate_index"],
            "regenerated": row["regenerated"],
            "original_worry_potential": row["original_worry_potential"],
            "regenerated_worry_potential": row["regenerated_worry_potential"],
            "final_trigger_status": row["final_trigger_status"],
            "best_matching_event_type": tq["best_matching_event_type"],
            "trigger_worry_potential": tq["worry_potential"],
            "trigger_event_type_fidelity": tq["event_type_fidelity"],
            "trigger_high_quality": tq["high_quality_trigger"],
            "worry_trigger_sufficiency": wq["trigger_sufficiency"],
            "worry_personalization": wq["personalization"],
            "worry_overall_valid": wq["overall_valid"],
            "worry_high_quality": wq["high_quality_worry"],
        })
    blind_path = review_dir / "future_event_v4_blind_review.csv"
    key_path = review_dir / "future_event_v4_review_key.csv"
    html_path = review_dir / "future_event_v4_blind_review.html"
    write_csv(blind_path, blind)
    write_csv(key_path, key)
    data = json.dumps(blind, ensure_ascii=False).replace("</", "<\\/")
    html = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>Future Event v4 Blind Review</title><style>body{max-width:1180px;margin:auto;background:#101827;color:#eef3fb;font:14px/1.5 system-ui}.card{background:#182237;border:1px solid #43536d;margin:14px;padding:14px;border-radius:8px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.box{background:#0e1729;padding:10px}select,textarea,button{margin:4px;padding:5px}textarea{width:100%;min-height:58px}@media(max-width:720px){.grid{grid-template-columns:1fr}}</style><h1>Future Event v4 Blind Review</h1><p>Model metadata is hidden. For event_type_fit, judge whether the trigger naturally reads as either a direct memory continuation or another persona-life event.</p><div id="r"></div><button id="save">CSV export</button><script>const D=__DATA__;const K=['trigger_plausibility','worry_potential','event_type_fit','trigger_to_C_validity','trigger_sufficiency','persona_history_consistency','personalization','emergence','naturalness'];const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));r.innerHTML=D.map((x,i)=>`<div class=card><b>${i+1}/${D.length} ${esc(x.blind_sample_id)}</b><details><summary>Persona</summary>${esc(x.persona)}</details><div class=grid><div class=box><b>Memory A</b><p>${esc(x.memory_a)}</p></div><div class=box><b>Memory B</b><p>${esc(x.memory_b)}</p></div></div><p><b>Trigger</b> ${esc(x.trigger)}</p><p><b>Current Worry</b> ${esc(x.current_worry)}</p>${K.map(k=>`${k}<select data-i="${x.blind_sample_id}" data-k="${k}"><option></option><option>0</option><option>1</option><option>2</option></select>`).join('<br>')}<br>overall_usable<select data-i="${x.blind_sample_id}" data-k="overall_usable"><option></option><option>YES</option><option>NO</option></select><textarea data-i="${x.blind_sample_id}" data-k="comment"></textarea></div>`).join('');save.onclick=()=>{const H=['blind_sample_id',...K,'overall_usable','comment'];const L=[H,...D.map(x=>[x.blind_sample_id,...H.slice(1).map(k=>document.querySelector(`[data-i="${x.blind_sample_id}"][data-k="${k}"]`).value)])];const q=x=>'"'+String(x).replaceAll('"','""')+'"';const b=new Blob([L.map(r=>r.map(q).join(',')).join('\\n')],{type:'text/csv'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='future_event_v4_human_annotations.csv';a.click()};</script></html>"""
    v1.atomic_text(html_path, html.replace("__DATA__", data))
    return {"csv": str(blind_path), "html": str(html_path), "key": str(key_path), "sample_count": len(blind)}


def write_calibration_template(path):
    v1.atomic_text(path, """# Future Event v4 Human Calibration

Human labels are not available yet. After annotation, compute:

- Ordinal metrics: weighted Cohen's kappa, Spearman correlation.
- Binary metrics: precision, recall, F1, Cohen kappa, confusion matrix.

Primary comparisons:

- Trigger: worry_potential.
- Current worry: trigger_sufficiency, personalization, overall_usable.
- Event type fit: requested/best-matching event type vs human fit.

Do not tune synthetic judge prompts again before this calibration pass.
""")


def write_report(path, stats, original, final, div, fields):
    comp = stats["event_type_comparison"]
    lines = ["# Future Event Generation v4", "", "## 1. Final framework", "", "PERSONA + ACCUMULATED MEMORY STATE -> FUTURE EVENT -> BLIND TRIGGER JUDGE -> CURRENT WORRY -> FUTURE WORRY JUDGE -> HUMAN CALIBRATION.", "", "## 2. Core table", "", "| metric | MEMORY_CONTINUATION | PERSONA_EVENT |", "|---|---:|---:|"]
    keys = ("original_triggers", "wp2_original_rate", "wp1_original_rate", "regeneration_count", "regeneration_wp2_success", "final_accepted_triggers", "mean_trigger_plausibility", "mean_event_type_fidelity", "high_quality_trigger_rate", "c_valid_rate", "c_high_quality_rate", "mean_trigger_sufficiency", "mean_personalization", "mean_emergence", "generated_situation_neither_source_rate")
    for key in keys:
        lines.append(f"| {key} | {comp['MEMORY_CONTINUATION'][key]} | {comp['PERSONA_EVENT'][key]} |")
    lines += ["", "## 3. Trigger Judge score distribution", "", "| metric | 0 | 1 | 2 | saturated? |", "|---|---:|---:|---:|---|"]
    for key, row in stats["trigger_score_distribution"].items():
        lines.append(f"| {key} | {row['0']} | {row['1']} | {row['2']} | {row['saturated']} |")
    lines += ["", "## 4. Worry Judge score distribution", "", "| metric | 0 | 1 | 2 | saturated? |", "|---|---:|---:|---:|---|"]
    for key, row in stats["worry_score_distribution"].items():
        lines.append(f"| {key} | {row['0']} | {row['1']} | {row['2']} | {row['saturated']} |")
    lines += ["", "## 5. Fidelity confusion", "", "| requested -> best matching | count |", "|---|---:|"]
    for key, count in stats["fidelity_confusion"].items():
        lines.append(f"| {key} | {count} |")
    lines += ["", "## 6. Persona Event diversity", "", f"- mean unique persona fields per pair: {stats['persona_event_diversity']['mean_unique_persona_fields']}", f"- mean persona field reuse rate: {stats['persona_event_diversity']['mean_field_reuse_rate']}", f"- trigger collapse rate: {stats['persona_event_diversity']['trigger_collapse_rate']}", "", "| persona_field | count | percentage |", "|---|---:|---:|"]
    total = sum(fields.values())
    for field, count in fields.most_common():
        lines.append(f"| {field} | {count} | {safe_div(count, total)} |")
    checks = [
        ("Self-contradictory fidelity adjusted", [x for x in original if x["trigger_quality"]["fidelity_postcheck_adjusted"]]),
        ("Trigger weak but WP=2", [x for x in original if x["trigger_quality"]["worry_potential"] == 2 and x["trigger_quality"]["trigger_plausibility"] <= 1]),
        ("C over-interpretation", [x for x in final if x["worry_quality"]["trigger_sufficiency"] <= 1]),
        ("Persona field repeated", [x for x in div if x["persona_field_reuse_rate"] and x["persona_field_reuse_rate"] > 0]),
        ("Source recap", [x for x in final if x["worry_quality"]["recap_failure"]]),
        ("Generic reaction", [x for x in final if x["worry_quality"]["generic_worry_failure"] or x["worry_quality"]["personalization"] == 0]),
    ]
    lines += ["", "## 7. Representative failure checks", ""]
    for title, rows in checks:
        lines += [f"### {title}", ""]
        if not rows:
            lines.append("- None found.")
        else:
            for row in rows[:5]:
                lines.append(f"- `{row.get('sample_id') or row.get('event_id') or row.get('pair_id')}` {row.get('trigger', '')}")
        lines.append("")
    lines += ["## 8. Representative good examples", ""]
    for event_type in TYPES:
        rows = [x for x in final if x["event_type"] == event_type]
        good = sorted(rows, key=lambda x: (x["worry_quality"]["high_quality_worry"], x["worry_quality"]["trigger_sufficiency"], x["worry_quality"]["personalization"]), reverse=True)[:3]
        lines += [f"### {event_type}", ""]
        for row in good:
            lines.append(f"- `{row['sample_id']}` Trigger: {row['trigger']} / C: {row['current_worry']}")
        lines.append("")
    lines += ["## 9. Human calibration", "", f"- Blind CSV: `{stats['human_review']['csv']}`", f"- Blind HTML: `{stats['human_review']['html']}`", f"- Answer key: `{stats['human_review']['key']}`", "", "This is the final synthetic-only prompt iteration. Next step: human calibration."]
    v1.atomic_text(path, "\n".join(lines) + "\n")


def main():
    a = parse_args()
    out = a.output_dir.resolve()
    if out.exists() and not a.resume and any(out.iterdir()):
        raise FileExistsError(f"refusing overwrite: {out}")
    out.mkdir(parents=True, exist_ok=True)
    pairs = v1.load_pairs(a)
    v1.write_json(out / "selected_pairs.json", pairs)
    failed = []
    gen = v1.model(a, a.generation_model)
    tj = gen if a.trigger_judge_model == a.generation_model else v1.model(a, a.trigger_judge_model)
    cj = gen if a.worry_judge_model == a.generation_model else v1.model(a, a.worry_judge_model)
    lg = gen if a.label_model == a.generation_model else v1.model(a, a.label_model)
    original = generate_events(pairs, out / "original_triggers.jsonl", gen, a, failed)
    original_judged = judge_events(original, out / "original_trigger_judgments.jsonl", tj, a, failed, "ORIGINAL")
    weak = [x for x in original_judged if x["trigger_quality"]["worry_potential"] == 1]
    regenerated = generate_events(pairs, out / "regenerated_triggers.jsonl", gen, a, failed, True, weak)
    regenerated_judged = judge_events(regenerated, out / "regenerated_trigger_judgments.jsonl", tj, a, failed, "REGEN")
    resolved = resolve(original_judged, regenerated_judged)
    v1.write_jsonl(out / "trigger_resolution.jsonl", resolved)
    worries = generate_worries(resolved, out / "current_worries.jsonl", gen, a, failed)
    final = judge_worries(worries, out / "current_worry_judgments.jsonl", cj, a, failed)
    labels = v1.label(final, out / "situation_labels.jsonl", lg, a, failed)
    for row in final:
        if row["sample_id"] in labels:
            row.update({k: labels[row["sample_id"]][k] for k in ("generated_primary_situation", "generated_secondary_situation")})
    div, fields = analyses(final, original_judged, a)
    v1.write_jsonl(out / "persona_event_diversity.jsonl", div)
    review = write_human_artifacts(a.human_review_dir.resolve(), final, a.seed + 41)
    write_calibration_template(a.human_calibration_template.resolve())
    tq = [x["trigger_quality"] for x in original_judged]
    wq = [x["worry_quality"] for x in final]
    stats = {
        "pairs": len(pairs),
        "original_triggers": len(original),
        "memory_triggers": sum(x["event_type"] == "MEMORY_CONTINUATION" for x in original),
        "persona_triggers": sum(x["event_type"] == "PERSONA_EVENT" for x in original),
        "original_wp2": sum(x["trigger_quality"]["worry_potential"] == 2 for x in original_judged),
        "original_wp1": len(weak),
        "regenerations": len(regenerated),
        "regeneration_wp2": sum(x["trigger_quality"]["worry_potential"] == 2 for x in regenerated_judged),
        "final_accepted_triggers": sum(x["final_trigger_status"] == "ACCEPT" for x in resolved),
        "generated_c": len(final),
        "valid_c": sum(x["worry_quality"]["overall_valid"] for x in final),
        "high_quality_c": sum(x["worry_quality"]["high_quality_worry"] for x in final),
        "human_review_sample_count": review["sample_count"],
        "event_type_comparison": {t: event_type_metrics(t, original_judged, resolved, final) for t in TYPES},
        "trigger_score_distribution": {k: score_dist(tq, k) for k in T_DIMS[:-1]},
        "worry_score_distribution": {k: score_dist(wq, k) for k in C_DIMS[2:]},
        "trigger_score2_rates": {k: score_dist(tq, k)["score2_rate"] for k in T_DIMS[:-1]},
        "worry_score2_rates": {k: score_dist(wq, k)["score2_rate"] for k in C_DIMS[2:]},
        "fidelity_confusion": {f"{a}->{b}": n for (a, b), n in sorted(Counter((x["event_type"], x["trigger_quality"]["best_matching_event_type"]) for x in original_judged).items())},
        "persona_field_usage": dict(fields),
        "persona_event_diversity": {
            "mean_unique_persona_fields": v1.mean([x["unique_persona_field_count"] for x in div]),
            "mean_field_reuse_rate": v1.mean([x["persona_field_reuse_rate"] for x in div]),
            "trigger_collapse_rate": v1.mean([x["trigger_collapse"] for x in div]),
        },
        "human_review": review,
        "failures": len(failed),
        "configuration": {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()},
    }
    v1.write_jsonl(out / "final_samples.jsonl", final)
    v1.write_json(out / "pilot_statistics.json", stats)
    v1.write_jsonl(out / "failed_rows.jsonl", failed)
    write_report(a.report.resolve(), stats, original_judged, final, div, fields)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"[REPORT] {a.report.resolve()}")
    print(f"[HUMAN CSV] {review['csv']}")
    print(f"[HUMAN HTML] {review['html']}")
    print(f"[HUMAN KEY] {review['key']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
