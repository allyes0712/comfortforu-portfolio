#!/usr/bin/env python3
"""Future-event generation v2. Writes only to a new experiment directory."""
from __future__ import annotations

import argparse, hashlib, json, math, random, sys, time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[2]
AI_ROOT = PIPELINE_ROOT.parent
V1_DIR = PIPELINE_ROOT / "future_worry/exp/trigger_centric_generation"
sys.path[:0] = [str(V1_DIR)]
import run_trigger_generation_pilot as v1

EVENT_TYPES = ("MEMORY_CONTINUATION", "PERSONA_EVENT", "NOVEL_LIFE_EVENT")
EVENT_RULES = {
    "MEMORY_CONTINUATION": "A/B의 concrete entity, goal, unresolved problem 또는 activity가 직접 다음 episode로 이어져야 한다.",
    "PERSONA_EVENT": "A/B 직접 continuation이 아니라 persona에 이미 명시된 직업·가족·관계·생활패턴·취미·거주환경의 새 사건이어야 한다.",
    "NOVEL_LIFE_EVENT": "persona의 명시된 반복 activity를 그대로 재사용하지 않고 persona/history와 양립하는 local하고 low-stakes인 새 일상 episode여야 한다.",
}
T_DIMS = ("trigger_plausibility", "persona_consistency", "history_consistency", "event_novelty", "worry_potential", "event_type_fidelity")
T_FLAGS = ("unsupported_major_event", "persona_contradiction", "history_contradiction", "source_recap_trigger", "implausible_jump")
C_DIMS = ("context_a_relevance", "context_b_relevance", "trigger_connection", "persona_history_consistency", "emergence", "naturalness", "personalization")
C_FLAGS = ("recap_failure", "redundant_failure", "forced_connection", "unsupported_major_fact", "persona_history_contradiction", "generic_worry_failure")


def args_parser():
    p = argparse.ArgumentParser()
    p.add_argument("--pair-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_composition_generation_pilot_15")
    p.add_argument("--source-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_dual_axis_pilot_10")
    p.add_argument("--persona-panel", type=Path, default=AI_ROOT / "data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl")
    p.add_argument("--v1-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_trigger_generation_ablation_v1_15")
    p.add_argument("--output-dir", type=Path, default=AI_ROOT / "data/experiments/nemotron_future_event_generation_v2_15")
    p.add_argument("--report", type=Path, default=AI_ROOT / "experiments/future_event_generation_v2.md")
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
    p.add_argument("--skip-inference", action="store_true")
    return p.parse_args()


def identity(tag, prompt, extra): return f"{tag}:{v1.prompt_hash(prompt)}:{extra}"


def parse_event(raw, requested):
    x = v1.extract_json_object(raw)
    if not isinstance(x.get("trigger"), str) or not x["trigger"].strip() or not isinstance(x.get("event_domain"), str) or not isinstance(x.get("event_trace"), dict):
        raise ValueError("invalid event generation output")
    return {"event_type": requested, "reported_event_type": x.get("event_type"), "event_domain": x["event_domain"], "trigger": x["trigger"].strip(), "event_trace": x["event_trace"]}


def generate_events(pairs, path, gen, a, failed):
    pp = HERE / "trigger_generator_prompt.md"; iid = identity("future_event_gen_v2", pp, f"{a.generation_model}:{a.temperature}")
    old = v1.read_jsonl(path) if a.resume and path.exists() else []; cache = {x["event_id"]: x for x in old if x.get("generator_identity") == iid}
    if not a.resume: v1.write_jsonl(path, [])
    for pi, pair in enumerate(pairs):
        for k, event_type in enumerate(EVENT_TYPES, 1):
            eid = f"{pair['pair_id']}:{event_type}"; seed = a.seed + pi * 1000 + k
            if eid in cache: continue
            q = v1.fill_prompt(pp, {"event_type": event_type, "event_type_rules": EVENT_RULES[event_type], "persona": pair["persona_summary"], "context_a": pair["context_a"], "context_b": pair["context_b"], "situation_a": pair["situation_a"] or "", "situation_a_secondary": pair.get("situation_a_secondary") or "", "situation_b": pair["situation_b"] or "", "situation_b_secondary": pair.get("situation_b_secondary") or ""})
            try:
                row = {**pair, "event_id": eid, **parse_event(gen.generate(q, max_new_tokens=800, temperature=a.temperature, seed=seed), event_type), "generator_model": a.generation_model, "temperature": a.temperature, "seed": seed, "generator_identity": iid}
                v1.append_jsonl(path, row); cache[eid] = row; print(f"[EVENT {len(cache)}/{len(pairs)*3}] {eid}", flush=True)
            except Exception as e: failed.append({"stage": "EVENT_GENERATION", "event_id": eid, "error": repr(e)})
    return [cache[f"{p['pair_id']}:{t}"] for p in pairs for t in EVENT_TYPES if f"{p['pair_id']}:{t}" in cache]


def parse_trigger_judge(raw):
    x = v1.extract_json_object(raw)
    if any(x.get(k) not in (0, 1, 2) for k in T_DIMS) or any(not isinstance(x.get(k), bool) for k in T_FLAGS): raise ValueError("invalid trigger v2 judgment")
    valid = all(x[k] >= 1 for k in T_DIMS) and not any(x[k] for k in T_FLAGS)
    high = x["trigger_plausibility"] == 2 and x["persona_consistency"] == 2 and x["history_consistency"] >= 1 and x["event_novelty"] == 2 and x["worry_potential"] == 2 and x["event_type_fidelity"] == 2 and not any(x[k] for k in T_FLAGS)
    return {**{k: x[k] for k in T_DIMS}, **{k: x[k] for k in T_FLAGS}, "model_valid_trigger": x.get("valid_trigger"), "model_high_quality_trigger": x.get("high_quality_trigger"), "valid_trigger": valid, "high_quality_trigger": high, "failure_reasons": x.get("failure_reasons", []), "reason": str(x.get("reason") or "")}


def judge_events(rows, path, gen, a, failed):
    pp = HERE / "trigger_judge_prompt.md"; iid = identity("trigger_judge_v2", pp, a.trigger_judge_model)
    old = v1.read_jsonl(path) if a.resume and path.exists() else []; cache = {x["event_id"]: x for x in old if x.get("judge_identity") == iid}
    if not a.resume: v1.write_jsonl(path, [])
    for i, r in enumerate(rows):
        if r["event_id"] in cache: continue
        q = v1.fill_prompt(pp, {"event_type": r["event_type"], "persona": r["persona_summary"], "context_a": r["context_a"], "context_b": r["context_b"], "trigger": r["trigger"]})
        try:
            x = {**r, "trigger_quality": parse_trigger_judge(gen.generate(q, max_new_tokens=700, temperature=0, seed=a.seed + 100000 + i)), "trigger_judge_model": a.trigger_judge_model, "judge_identity": iid}
            v1.append_jsonl(path, x); cache[r["event_id"]] = x; print(f"[EVENT JUDGE {len(cache)}/{len(rows)}]", flush=True)
        except Exception as e: failed.append({"stage": "EVENT_JUDGE", "event_id": r["event_id"], "error": repr(e)})
    return [cache[r["event_id"]] for r in rows if r["event_id"] in cache]


def generate_worries(rows, path, gen, a, failed):
    pp = HERE / "current_worry_generator_prompt.md"; iid = identity("future_worry_gen_v2", pp, f"{a.generation_model}:{a.temperature}")
    old = v1.read_jsonl(path) if a.resume and path.exists() else []; cache = {x["event_id"]: x for x in old if x.get("worry_generator_identity") == iid}
    if not a.resume: v1.write_jsonl(path, [])
    valid = [r for r in rows if r["trigger_quality"]["valid_trigger"]]
    for i, r in enumerate(valid):
        if r["event_id"] in cache: continue
        q = v1.fill_prompt(pp, {"persona": r["persona_summary"], "context_a": r["context_a"], "context_b": r["context_b"], "trigger": r["trigger"]})
        try:
            parsed = v1.parse_worry(gen.generate(q, max_new_tokens=700, temperature=a.temperature, seed=a.seed + 200000 + i))
            x = {**r, "sample_id": r["event_id"] + ":C", **parsed, "worry_generator_model": a.generation_model, "worry_generator_identity": iid}
            v1.append_jsonl(path, x); cache[r["event_id"]] = x; print(f"[WORRY {len(cache)}/{len(valid)}]", flush=True)
        except Exception as e: failed.append({"stage": "WORRY_GENERATION", "event_id": r["event_id"], "error": repr(e)})
    return [cache[r["event_id"]] for r in valid if r["event_id"] in cache]


def parse_worry_judge(raw):
    x = v1.extract_json_object(raw)
    if any(x.get(k) not in (0, 1, 2) for k in C_DIMS) or any(not isinstance(x.get(k), bool) for k in C_FLAGS): raise ValueError("invalid worry v2 judgment")
    core = ("trigger_connection", "persona_history_consistency", "emergence", "naturalness", "personalization")
    valid = all(x[k] >= 1 for k in core) and not any(x[k] for k in C_FLAGS)
    high = all(x[k] == 2 for k in core) and not any(x[k] for k in C_FLAGS)
    return {**{k: x[k] for k in C_DIMS}, **{k: x[k] for k in C_FLAGS}, "model_overall_valid": x.get("overall_valid"), "model_high_quality_worry": x.get("high_quality_worry"), "overall_valid": valid, "high_quality_worry": high, "failure_reasons": x.get("failure_reasons", []), "reason": str(x.get("reason") or "")}


def judge_worries(rows, path, gen, a, failed):
    pp = HERE / "current_worry_judge_prompt.md"; iid = identity("future_worry_judge_v2", pp, a.worry_judge_model)
    old = v1.read_jsonl(path) if a.resume and path.exists() else []; cache = {x["sample_id"]: x for x in old if x.get("judge_identity") == iid}
    if not a.resume: v1.write_jsonl(path, [])
    for i, r in enumerate(rows):
        if r["sample_id"] in cache: continue
        q = v1.fill_prompt(pp, {"persona": r["persona_summary"], "context_a": r["context_a"], "context_b": r["context_b"], "trigger": r["trigger"], "current_worry": r["current_worry"]})
        try:
            x = {**r, "worry_quality": parse_worry_judge(gen.generate(q, max_new_tokens=750, temperature=0, seed=a.seed + 300000 + i)), "worry_judge_model": a.worry_judge_model, "judge_identity": iid}
            v1.append_jsonl(path, x); cache[r["sample_id"]] = x; print(f"[WORRY JUDGE {len(cache)}/{len(rows)}]", flush=True)
        except Exception as e: failed.append({"stage": "WORRY_JUDGE", "sample_id": r["sample_id"], "error": repr(e)})
    return [cache[r["sample_id"]] for r in rows if r["sample_id"] in cache]


def entropy(values):
    n = len(values)
    return -sum((c/n) * math.log2(c/n) for c in Counter(values).values()) if n else None


def diversity(rows, a):
    if not rows: return []
    triggers = [x["trigger"] for x in rows]; worries = [x["current_worry"] for x in rows]
    vectors = v1.embed_all(triggers + worries, a); n = len(rows); tv, wv = vectors[:n], vectors[n:]; index = {x["sample_id"]: i for i, x in enumerate(rows)}; groups = defaultdict(list)
    for x in rows: groups[x["pair_id"]].append(x)
    out = []
    for pid, xs in groups.items():
        tp = list(combinations(xs, 2)); ts = [v1.cosine(tv[index[x["sample_id"]]], tv[index[y["sample_id"]]]) for x, y in tp]; ws = [v1.cosine(wv[index[x["sample_id"]]], wv[index[y["sample_id"]]]) for x, y in tp]; lex = [v1.lexical(x["trigger"], y["trigger"]) for x, y in tp]
        situations = [x.get("generated_primary_situation") for x in xs]
        out.append({"pair_id": pid, "unique_event_domain_count": len({x["event_domain"] for x in xs}), "pairwise_trigger_embedding_similarity": ts, "mean_trigger_embedding_similarity": v1.mean(ts), "pairwise_trigger_lexical_similarity": lex, "mean_trigger_lexical_similarity": v1.mean(lex), "pairwise_worry_embedding_similarity": ws, "mean_worry_embedding_similarity": v1.mean(ws), "unique_generated_situation_count": len(set(situations)), "generated_situation_entropy": entropy(situations), "trigger_collapse": any(x >= .85 for x in ts)})
    return out


def type_metrics(events, worries):
    tq = [x["trigger_quality"] for x in events]; cq = [x["worry_quality"] for x in worries]
    neither = [x.get("generated_primary_situation") not in (x["situation_a"], x["situation_b"]) for x in worries]
    inclusive = [bool({x.get("generated_primary_situation"), x.get("generated_secondary_situation")} & {x.get("situation_a"), x.get("situation_a_secondary"), x.get("situation_b"), x.get("situation_b_secondary")} - {None}) for x in worries]
    return {"events": len(events), "valid_triggers": sum(x["valid_trigger"] for x in tq), "valid_trigger_rate": v1.mean([x["valid_trigger"] for x in tq]), "high_quality_triggers": sum(x["high_quality_trigger"] for x in tq), "high_quality_trigger_rate": v1.mean([x["high_quality_trigger"] for x in tq]), **{f"mean_{k}": v1.mean([x[k] for x in tq]) for k in T_DIMS}, "generated_worries": len(worries), "valid_worries": sum(x["overall_valid"] for x in cq), "overall_valid_rate": v1.mean([x["overall_valid"] for x in cq]), "high_quality_worries": sum(x["high_quality_worry"] for x in cq), "high_quality_worry_rate": v1.mean([x["high_quality_worry"] for x in cq]), **{f"mean_{k}": v1.mean([x[k] for x in cq]) for k in C_DIMS}, "primary_neither_source_rate": v1.mean(neither), "inclusive_source_overlap_rate": v1.mean(inclusive), "unique_primary_situations": len({x.get("generated_primary_situation") for x in worries}), "situation_entropy": entropy([x.get("generated_primary_situation") for x in worries]), **{f"{k}_rate": v1.mean([x[k] for x in tq]) for k in T_FLAGS}, **{f"{k}_rate": v1.mean([x[k] for x in cq]) for k in C_FLAGS}}


def aggregate(events, worries):
    return {t: type_metrics([x for x in events if x["event_type"] == t], [x for x in worries if x["event_type"] == t]) for t in EVENT_TYPES}


def make_report(path, pairs, events, worries, metrics, div, a):
    L = ["# Future Event Generation v2", "", "## 1. 목적", "", "A+B composition 대신 persona와 accumulated memory에서 자연스러운 다음 episode와 개인화된 CURRENT WORRY를 생성한다.", "", "## 2. v1 → v2", "", "- taxonomy: Direct/Adjacent/Cross → Memory Continuation/Persona Event/Novel Life Event", "- Trigger Judge: worry_potential 및 event_type_fidelity 추가", "- C Judge: A/B relevance를 diagnostic으로 유지하되 gate에서 제거하고 personalization을 추가", "", f"Generator와 두 Judge가 같은 모델: `{a.generation_model == a.trigger_judge_model == a.worry_judge_model}`", "", "## 3. Event type comparison", "", "| metric | MEMORY_CONTINUATION | PERSONA_EVENT | NOVEL_LIFE_EVENT |", "|---|---:|---:|---:|"]
    keys = ("valid_trigger_rate", "high_quality_trigger_rate", "mean_trigger_plausibility", "mean_worry_potential", "mean_event_type_fidelity", "overall_valid_rate", "high_quality_worry_rate", "mean_personalization", "mean_emergence", "mean_naturalness", "mean_context_a_relevance", "mean_context_b_relevance", "primary_neither_source_rate", "unique_primary_situations", "situation_entropy")
    for k in keys: L.append("| " + k + " | " + " | ".join(str(metrics[t].get(k)) for t in EVENT_TYPES) + " |")
    L += ["", "## 4. Fidelity / worry potential", ""]
    for t in EVENT_TYPES:
        xs = [x for x in events if x["event_type"] == t]; L.append(f"- {t}: fidelity=2 {v1.mean([x['trigger_quality']['event_type_fidelity']==2 for x in xs])}, worry_potential mean {metrics[t]['mean_worry_potential']}")
    L += ["", "## 5. Diversity", "", f"- mean unique event domains: {v1.mean([x['unique_event_domain_count'] for x in div])}", f"- mean trigger embedding similarity: {v1.mean([x['mean_trigger_embedding_similarity'] for x in div])}", f"- mean C embedding similarity: {v1.mean([x['mean_worry_embedding_similarity'] for x in div])}", f"- trigger collapse rate: {v1.mean([x['trigger_collapse'] for x in div])}", f"- mean generated situation entropy: {v1.mean([x['generated_situation_entropy'] for x in div])}", "", "## 6. Side-by-side examples", ""]
    for p in pairs[:3]:
        L += [f"### `{p['pair_id']}`", "", f"**PERSONA:** {p['persona_summary']}", "", f"**MEMORY A:** {p['context_a']}", "", f"**MEMORY B:** {p['context_b']}", ""]
        for t in EVENT_TYPES:
            x = next((z for z in worries if z["pair_id"] == p["pair_id"] and z["event_type"] == t), None)
            if x: L += [f"**{t}**", "", f"Trigger: {x['trigger']}", "", f"> C: {x['current_worry']}", ""]
    L += ["## 7. Representative good / weak examples", ""]
    for t in EVENT_TYPES:
        xs = [x for x in worries if x["event_type"] == t]; ranked = sorted(xs, key=lambda x: (x["worry_quality"]["high_quality_worry"], x["worry_quality"]["overall_valid"], x["trigger_quality"]["worry_potential"], x["worry_quality"]["personalization"]))
        weak = ranked[0]; good = list(reversed(ranked))[:2]
        L += [f"### {t}", "", f"- Good `{good[0]['sample_id']}`: {good[0]['trigger']} → {good[0]['current_worry']}", f"- Good `{good[1]['sample_id']}`: {good[1]['trigger']} → {good[1]['current_worry']}", f"- Weak `{weak['sample_id']}`: {weak['trigger']} → {weak['current_worry']}", ""]
    L += ["## 8. V1 comparison", "", "v1 taxonomy와 v2 taxonomy는 직접 동일 category가 아니므로 전체 수준의 참고 비교만 한다.", ""]
    if (a.v1_dir / "pilot_statistics.json").exists():
        old = json.loads((a.v1_dir / "pilot_statistics.json").read_text(encoding="utf-8")); L += [f"- v1 valid triggers: {old.get('valid_triggers')}/{old.get('generated_triggers')}", f"- v1 end-to-end usable: {old.get('end_to_end_usable')}/{old.get('generated_worries')}", ""]
    low_rel_personal = [x for x in worries if x["worry_quality"]["context_a_relevance"] == 0 and x["worry_quality"]["context_b_relevance"] == 0 and x["worry_quality"]["personalization"] >= 1]
    L += ["## 9. Diagnostic", "", f"- A/B relevance가 모두 0이나 personalization>=1인 sample: {len(low_rel_personal)}", "- Fidelity confusion 후보는 event_type_fidelity<2인 row를 final_samples.jsonl에서 확인한다.", "", "## 10. Scale-up recommendation", "", "실제 점수 및 blind human review를 함께 보고 event type별 sampling 비율을 확정한다."]
    v1.atomic_text(path, "\n".join(L) + "\n")


def human_review(path, rows, seed):
    xs = list(rows); random.Random(seed).shuffle(xs); manifest = []; blind = []
    for i, x in enumerate(xs, 1):
        bid = f"FE{i:03d}-{hashlib.sha1(x['sample_id'].encode()).hexdigest()[:6]}"; manifest.append({"sample_id": bid, "source_sample_id": x["sample_id"], "event_type": x["event_type"]}); blind.append({"sample_id": bid, "persona": x["persona_summary"], "memory_a": x["context_a"], "memory_b": x["context_b"], "trigger": x["trigger"], "current_worry": x["current_worry"]})
    data = json.dumps(blind, ensure_ascii=False).replace("</", "<\\/")
    html = '''<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>Future Event v2 Blind Review</title><style>body{max-width:1180px;margin:auto;background:#0b1220;color:#edf3ff;font:14px/1.5 system-ui}.card{background:#172238;border:1px solid #3b4c70;padding:14px;margin:14px;border-radius:9px}.ab{display:grid;grid-template-columns:1fr 1fr;gap:8px}.box{background:#0e1729;padding:10px}select,textarea,button{margin:3px;padding:5px}textarea{width:100%}@media(max-width:700px){.ab{grid-template-columns:1fr}}</style></head><body><h1>Blind Future Event → Worry Review</h1><div id="r"></div><button id="save">CSV export</button><script>const D=__DATA__,K=['trigger_plausible','persona_consistent','novel_event','worry_potential','trigger_to_c_validity','persona_history_consistency','emergence','naturalness','personalization'],e=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));document.querySelector('#r').innerHTML=D.map((x,i)=>`<div class="card"><b>${i+1}/${D.length} ${e(x.sample_id)}</b><details><summary>Persona</summary><p>${e(x.persona)}</p></details><div class="ab"><div class="box"><b>Memory A</b><p>${e(x.memory_a)}</p></div><div class="box"><b>Memory B</b><p>${e(x.memory_b)}</p></div></div><p><b>Trigger</b> ${e(x.trigger)}</p><p><b>Current Worry</b> ${e(x.current_worry)}</p>${K.map(k=>`${k}<select data-i="${x.sample_id}" data-k="${k}"><option></option><option>0</option><option>1</option><option>2</option></select>`).join('<br>')}<br>forced<select data-i="${x.sample_id}" data-k="forced"><option></option><option>YES</option><option>NO</option></select><br>overall_usable<select data-i="${x.sample_id}" data-k="overall_usable"><option></option><option>YES</option><option>NO</option></select><textarea data-i="${x.sample_id}" data-k="comment"></textarea></div>`).join('');document.querySelector('#save').onclick=()=>{const H=['sample_id',...K,'forced','overall_usable','comment'],L=[H,...D.map(x=>[x.sample_id,...H.slice(1).map(k=>document.querySelector(`[data-i="${x.sample_id}"][data-k="${k}"]`).value)])],q=x=>'"'+String(x).replaceAll('"','""')+'"',b=new Blob([L.map(r=>r.map(q).join(',')).join('\n')],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='future_event_v2_human.csv';a.click()};</script></body></html>'''
    v1.atomic_text(path, html.replace("__DATA__", data)); return manifest


def main():
    a = args_parser(); out = a.output_dir.resolve()
    if out.exists() and not a.resume and any(out.iterdir()): raise FileExistsError(f"refusing overwrite: {out}")
    out.mkdir(parents=True, exist_ok=True); pairs = v1.load_pairs(a); v1.write_json(out / "selected_pairs.json", pairs); failed = []
    if a.skip_inference:
        events = v1.read_jsonl(out / "events.jsonl"); judged = v1.read_jsonl(out / "trigger_judgments.jsonl"); worries = v1.read_jsonl(out / "current_worries.jsonl"); final = v1.read_jsonl(out / "current_worry_judgments.jsonl"); labels = {x["sample_id"]: x for x in v1.read_jsonl(out / "situation_labels.jsonl")}
    else:
        gen = v1.model(a, a.generation_model); tg = gen if a.trigger_judge_model == a.generation_model else v1.model(a, a.trigger_judge_model); wg = gen if a.worry_judge_model == a.generation_model else v1.model(a, a.worry_judge_model); lg = gen if a.label_model == a.generation_model else v1.model(a, a.label_model)
        events = generate_events(pairs, out / "events.jsonl", gen, a, failed); judged = judge_events(events, out / "trigger_judgments.jsonl", tg, a, failed); worries = generate_worries(judged, out / "current_worries.jsonl", gen, a, failed); final = judge_worries(worries, out / "current_worry_judgments.jsonl", wg, a, failed); labels = v1.label(final, out / "situation_labels.jsonl", lg, a, failed)
    for x in final:
        if x["sample_id"] in labels: x.update({k: labels[x["sample_id"]][k] for k in ("generated_primary_situation", "generated_secondary_situation")})
    div = diversity(final, a); v1.write_jsonl(out / "diversity.jsonl", div); metrics = aggregate(judged, final)
    stats = {"pairs": len(pairs), "events": len(events), "valid_triggers": sum(x["trigger_quality"]["valid_trigger"] for x in judged), "high_quality_triggers": sum(x["trigger_quality"]["high_quality_trigger"] for x in judged), "generated_worries": len(final), "valid_worries": sum(x["worry_quality"]["overall_valid"] for x in final), "high_quality_worries": sum(x["worry_quality"]["high_quality_worry"] for x in final), "event_type_comparison": metrics, "diversity": {"mean_unique_event_domains": v1.mean([x["unique_event_domain_count"] for x in div]), "mean_trigger_embedding_similarity": v1.mean([x["mean_trigger_embedding_similarity"] for x in div]), "mean_worry_embedding_similarity": v1.mean([x["mean_worry_embedding_similarity"] for x in div]), "trigger_collapse_rate": v1.mean([x["trigger_collapse"] for x in div])}, "failures": len(failed), "configuration": {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()}}
    v1.write_jsonl(out / "final_samples.jsonl", final); v1.write_json(out / "pilot_statistics.json", stats); v1.write_jsonl(out / "failed_rows.jsonl", failed); make_report(a.report.resolve(), pairs, judged, final, metrics, div, a); v1.write_json(out / "human_review_manifest.json", human_review(out / "human_review.html", final, a.seed + 9)); print(json.dumps(stats, ensure_ascii=False, indent=2)); print(f"[REPORT] {a.report.resolve()}\n[HUMAN] {out/'human_review.html'}")
    return 0


if __name__ == "__main__": raise SystemExit(main())
