#!/usr/bin/env python3
"""Three-condition source-echo ablation for realized Context Composition."""
from __future__ import annotations

import argparse, csv, hashlib, json, math, os, random, statistics, sys, time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[1]
AI_ROOT = PIPELINE_ROOT.parent
sys.path[:0] = [str(PIPELINE_ROOT), str(AI_ROOT / "finetuning/src"), str(HERE), str(HERE.parent / "temporal_grouping")]

from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator
from worry_model.pipeline import build_prompt, parse_and_validate
from worry_model.schema_v2 import SITUATION_LABELS
from run_temporal_similarity_grouping import embed_ollama
from run_composition_generation_pilot import read_jsonl, write_json, write_jsonl, append_jsonl, atomic_text, fill_prompt, prompt_hash

CONDITIONS = ("RAW_ONLY", "RAW_PLUS_SITUATION", "LATENT_COMPOSITION")
TRIGGER_FAMILIES = ("OPPORTUNITY_OR_CHOICE", "FEEDBACK_OR_RELATION", "CHANGE_OR_CONSEQUENCE")
MECHANISMS = {"RESOURCE_CONFLICT","GOAL_CONFLICT","ROLE_CONFLICT","IDENTITY_CONFLICT","COMPETING_OBLIGATIONS","REINFORCING_PRESSURE","SHARED_ENTITY_DIFFERENT_PRESSURES","OPPORTUNITY_VS_RISK","OTHER"}
DEFAULT_BASE = AI_ROOT / "data/experiments/nemotron_composition_generation_pilot_15"
DEFAULT_SOURCE = AI_ROOT / "data/experiments/nemotron_dual_axis_pilot_10"
DEFAULT_OUTPUT = AI_ROOT / "data/experiments/nemotron_context_generation_ablation_v1_15"
DEFAULT_REPORT = AI_ROOT.parent / "docs/context_generation_ablation_v1.md"

def args_parse():
    p=argparse.ArgumentParser(description="Compare RAW_ONLY, RAW_PLUS_SITUATION, and LATENT_COMPOSITION")
    p.add_argument("--base-pilot-dir",type=Path,default=DEFAULT_BASE); p.add_argument("--source-dir",type=Path,default=DEFAULT_SOURCE)
    p.add_argument("--output-dir",type=Path,default=DEFAULT_OUTPUT); p.add_argument("--report",type=Path,default=DEFAULT_REPORT)
    p.add_argument("--num-pairs",type=int,default=15); p.add_argument("--candidates-per-condition",type=int,default=3)
    p.add_argument("--temperature",type=float,default=.9); p.add_argument("--generation-model",default="gemma4:26b")
    p.add_argument("--judge-model",default="gemma4:26b"); p.add_argument("--label-model",default="gemma4:26b")
    p.add_argument("--embedding-model",default="qwen3-embedding:8b"); p.add_argument("--ollama-url",default="http://127.0.0.1:11434")
    p.add_argument("--seed",type=int,default=3407); p.add_argument("--resume",action="store_true"); p.add_argument("--skip-inference",action="store_true")
    return p.parse_args()

def identity(name,path,extra=""): return f"{name}:{prompt_hash(path)}:{extra}"
def model(url,name): return OllamaTextGenerator({"name_or_path":name,"ollama_url":url.rstrip("/")+"/api/generate","timeout_seconds":600,"enable_thinking":False})
def pct(x): return f"{100*x:.1f}%" if x is not None else "—"
def mean(xs): return sum(xs)/len(xs) if xs else None

def load_pairs(base:Path, source:Path, n:int):
    pairs=json.loads((base/"selected_pairs.json").read_text(encoding="utf-8"))[:n]
    nodes={r["node_id"]:r for r in read_jsonl(source/"atomic_worries.jsonl")}
    out=[]
    for pair in pairs:
        a,b=nodes[pair["node_a"]],nodes[pair["node_b"]]
        am,bm=a.get("metadata",{}),b.get("metadata",{})
        out.append({**pair,"situation_a":am.get("predicted_situation_primary"),"situation_a_secondary":am.get("predicted_situation_secondary"),"situation_b":bm.get("predicted_situation_primary"),"situation_b_secondary":bm.get("predicted_situation_secondary")})
    return out

def parse_latent(raw):
    v=extract_json_object(raw)
    for side in ("latent_a","latent_b"):
        if not isinstance(v.get(side),dict) or any(not isinstance(v[side].get(k),str) or not v[side][k].strip() for k in ("goal_or_need","constraint_or_pressure","state")): raise ValueError(f"invalid {side}")
    mech=v.get("interaction_mechanism")
    if mech not in MECHANISMS: raise ValueError(f"invalid mechanism {mech}")
    return {"latent_a":v["latent_a"],"latent_b":v["latent_b"],"interaction_mechanism":mech,"latent_reason":str(v.get("reason") or "")}

def latent_stage(pairs,path,generator,resume,seed,failed):
    pp=HERE/"latent_abstraction_prompt.md"; ident=identity("latent_v1",pp)
    existing=read_jsonl(path) if resume and path.exists() else []; cache={r["pair_id"]:r for r in existing if r.get("identity")==ident}
    if not resume: write_jsonl(path,[])
    for i,p in enumerate(pairs):
        if p["pair_id"] in cache: continue
        prompt=fill_prompt(pp,{"context_a":p["context_a"],"context_b":p["context_b"],"situation_a":str(p["situation_a"]),"situation_b":str(p["situation_b"])})
        try:
            row={"pair_id":p["pair_id"],**parse_latent(generator.generate(prompt,max_new_tokens=600,temperature=0,seed=seed+50000+i)),"identity":ident}; append_jsonl(path,row); cache[p["pair_id"]]=row; print(f"[LATENT {len(cache)}/{len(pairs)}] {p['pair_id']}",flush=True)
        except Exception as e: failed.append({"stage":"LATENT","pair_id":p["pair_id"],"error":repr(e)})
    return cache

def condition_instruction(c):
    return {"RAW_ONLY":"raw A/B만 사용한다. Situation label이나 latent abstraction은 제공되지 않는다.","RAW_PLUS_SITUATION":"raw A/B와 각 source situation을 참고한다. Source Situation labels describe the past contexts only. They are not target labels for the new worry. Do not force the new worry to belong to either source label.","LATENT_COMPOSITION":"raw source는 hallucination 방지용 grounding reference로만 확인한다. 원문 표현을 직접 재사용하기보다 latent representation과 interaction mechanism을 중심으로 trigger와 C를 작성한다."}[c]

def input_block(p,c,lat):
    raw=f"[PAST CONTEXT A]\n{p['context_a']}\n\n[PAST CONTEXT B]\n{p['context_b']}"
    if c=="RAW_ONLY": return raw
    if c=="RAW_PLUS_SITUATION": return f"{raw}\n\n[SOURCE SITUATION A — past only]\n{p['situation_a']}\n\n[SOURCE SITUATION B — past only]\n{p['situation_b']}"
    return f"{raw}\n\n[LATENT A]\n{json.dumps(lat['latent_a'],ensure_ascii=False)}\n\n[LATENT B]\n{json.dumps(lat['latent_b'],ensure_ascii=False)}\n\n[INTERACTION MECHANISM]\n{lat['interaction_mechanism']}"

def parse_generation(raw,expected_family):
    v=extract_json_object(raw); tr=v.get("trigger"); cw=v.get("current_worry"); trace=v.get("generation_trace")
    if not isinstance(tr,str) or not tr.strip() or not isinstance(cw,str) or not cw.strip() or not isinstance(trace,dict): raise ValueError("invalid generation")
    return {"reported_trigger_family":v.get("trigger_family"),"trigger":tr.strip(),"current_worry":cw.strip(),"generation_trace":trace,"trigger_family":expected_family}

def generation_stage(pairs,latents,path,generator,args,failed):
    pp=HERE/"ablation_generator_prompt.md"; ident=identity("ablation_gen_v1",pp,f"{args.generation_model}:{args.temperature}")
    existing=read_jsonl(path) if args.resume and path.exists() else []; cache={r["sample_id"]:r for r in existing if r.get("generator_identity")==ident}
    if not args.resume: write_jsonl(path,[])
    total=len(pairs)*len(CONDITIONS)*args.candidates_per_condition
    for pi,p in enumerate(pairs):
      for ci,c in enumerate(CONDITIONS):
       for k in range(1,args.candidates_per_condition+1):
        fam=TRIGGER_FAMILIES[(k-1)%len(TRIGGER_FAMILIES)]; sid=f"{p['pair_id']}:{c}:c{k}"; request_seed=args.seed+pi*1000+ci*100+k
        if sid in cache: continue
        lat=latents.get(p["pair_id"])
        if c=="LATENT_COMPOSITION" and not lat: failed.append({"stage":"GENERATION","sample_id":sid,"error":"missing latent"}); continue
        prompt=fill_prompt(pp,{"condition":c,"trigger_family":fam,"condition_instruction":condition_instruction(c),"input_block":input_block(p,c,lat)})
        try:
            parsed=parse_generation(generator.generate(prompt,max_new_tokens=1000,temperature=args.temperature,seed=request_seed),fam)
            row={**p,"sample_id":sid,"condition":c,"candidate_index":k,"latent_a":lat["latent_a"] if c=="LATENT_COMPOSITION" else None,"latent_b":lat["latent_b"] if c=="LATENT_COMPOSITION" else None,"interaction_mechanism":lat["interaction_mechanism"] if c=="LATENT_COMPOSITION" else None,**parsed,"generator_model":args.generation_model,"temperature":args.temperature,"request_seed":request_seed,"generator_identity":ident}
            append_jsonl(path,row);cache[sid]=row;print(f"[GENERATE {len(cache)}/{total}] {sid}",flush=True)
        except Exception as e: failed.append({"stage":"GENERATION","sample_id":sid,"error":repr(e)});print(f"[FAILED GENERATE] {sid} {e}",flush=True)
    order=[f"{p['pair_id']}:{c}:c{k}" for p in pairs for c in CONDITIONS for k in range(1,args.candidates_per_condition+1)]
    return [cache[x] for x in order if x in cache]

def parse_quality(raw):
    v=extract_json_object(raw); dims=("context_a_utilization","context_b_utilization","interaction_validity","joint_dependency","emergence","trigger_plausibility","naturalness"); flags=("recap_failure","source_echo_failure","unsupported_major_fact","unsupported_causality","unsupported_tension","one_context_only_failure")
    if any(v.get(k) not in (0,1,2) for k in dims): raise ValueError("invalid quality dimension")
    if any(not isinstance(v.get(k),bool) for k in flags): raise ValueError("invalid quality flag")
    reasons=v.get("failure_reasons",[])
    strong=v["context_a_utilization"]>=1 and v["context_b_utilization"]>=1 and v["interaction_validity"]==2 and v["joint_dependency"]==2 and v["emergence"]==2 and not any(v[k] for k in flags) and v["trigger_plausibility"]>=1 and v["naturalness"]>=1
    return {**{k:v[k] for k in dims},**{k:v[k] for k in flags},"model_strong_multi_context":v.get("strong_multi_context"),"strong_multi_context":strong,"failure_reasons":reasons if isinstance(reasons,list) else [],"reason":str(v.get("reason") or "")}

def quality_stage(rows,path,generator,args,failed):
    pp=HERE/"ablation_quality_judge_prompt.md"; ident=identity("ablation_quality_v1",pp,args.judge_model)
    existing=read_jsonl(path) if args.resume and path.exists() else [];cache={r["sample_id"]:r for r in existing if r.get("judge_identity")==ident}
    if not args.resume: write_jsonl(path,[])
    for i,r in enumerate(rows):
        if r["sample_id"] in cache:continue
        prompt=fill_prompt(pp,{"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"],"current_worry":r["current_worry"]})
        try:
            row={**r,"quality":parse_quality(generator.generate(prompt,max_new_tokens=700,temperature=0,seed=args.seed+100000+i)),"judge_model":args.judge_model,"judge_identity":ident};append_jsonl(path,row);cache[r["sample_id"]]=row;print(f"[JUDGE {len(cache)}/{len(rows)}] {r['sample_id']}",flush=True)
        except Exception as e:failed.append({"stage":"QUALITY","sample_id":r["sample_id"],"error":repr(e)})
    return [cache[r["sample_id"]] for r in rows if r["sample_id"] in cache]

def label_stage(rows,path,generator,args,failed):
    ident=f"v2_understanding:{args.label_model}";existing=read_jsonl(path) if args.resume and path.exists() else [];cache={r["sample_id"]:r for r in existing if r.get("label_identity")==ident}
    if not args.resume:write_jsonl(path,[])
    for i,r in enumerate(rows):
        if r["sample_id"] in cache:continue
        last_error=None
        for attempt in range(1,4):
            try:
                raw=generator.generate(build_prompt("v2","understanding",r["current_worry"]),max_new_tokens=600,temperature=0,seed=args.seed+200000+i+attempt*1000);parsed=parse_and_validate("v2","understanding",raw)
                payload=parsed.get("payload") or {};sit=payload.get("situation") or {}
                situation_valid=sit.get("primary") in SITUATION_LABELS and (sit.get("secondary") is None or sit.get("secondary") in SITUATION_LABELS) and sit.get("primary")!=sit.get("secondary")
                if not situation_valid:raise ValueError(parsed["errors"])
                row={"sample_id":r["sample_id"],"generated_primary_situation":sit["primary"],"generated_secondary_situation":sit["secondary"],"understanding":payload,"understanding_fully_valid":parsed["valid"],"understanding_validation_errors":parsed["errors"],"label_model":args.label_model,"label_identity":ident,"label_attempts":attempt};append_jsonl(path,row);cache[r["sample_id"]]=row;print(f"[LABEL {len(cache)}/{len(rows)}] {r['sample_id']} attempt={attempt} full_valid={parsed['valid']}",flush=True);break
            except Exception as e:last_error=e;print(f"[RETRY LABEL {attempt}/3] {r['sample_id']} {e}",flush=True)
        if r["sample_id"] not in cache:failed.append({"stage":"LABEL","sample_id":r["sample_id"],"error":repr(last_error)})
    return cache

def cosine(a,b):return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
def embed_chunked(texts,args,chunk_size=24):
    vectors=[]
    for start in range(0,len(texts),chunk_size):
        chunk=texts[start:start+chunk_size];last_error=None
        for attempt in range(1,4):
            try:vectors.extend(embed_ollama(chunk,args.embedding_model,args.ollama_url));print(f"[EMBED {min(start+len(chunk),len(texts))}/{len(texts)}]",flush=True);break
            except Exception as e:last_error=e;print(f"[RETRY EMBED {attempt}/3] offset={start} {e}",flush=True);time.sleep(attempt*2)
        else:raise RuntimeError(f"embedding failed at offset {start}: {last_error}")
    return vectors

def diversity_stage(rows,args):
    texts=[r["trigger"] for r in rows]+[r["current_worry"] for r in rows]; vecs=embed_chunked(texts,args); n=len(rows);tv,wv=vecs[:n],vecs[n:];idx={r["sample_id"]:i for i,r in enumerate(rows)};result=[]
    by=defaultdict(list)
    for r in rows:by[(r["pair_id"],r["condition"])].append(r)
    for (pid,c),items in by.items():
        tp=[];wp=[]
        for a,b in combinations(items,2):tp.append(cosine(tv[idx[a["sample_id"]]],tv[idx[b["sample_id"]]]));wp.append(cosine(wv[idx[a["sample_id"]]],wv[idx[b["sample_id"]]]))
        trigger_collapse=sum(x>=.85 for x in tp)>=1
        result.append({"pair_id":pid,"condition":c,"unique_trigger_family_count":len({x["trigger_family"] for x in items}),"pairwise_trigger_text_similarity":tp,"pairwise_current_worry_embedding_similarity":wp,"mean_trigger_similarity":mean(tp),"mean_worry_similarity":mean(wp),"trigger_diversity_score":1-mean(tp) if tp else None,"worry_diversity_score":1-mean(wp) if wp else None,"trigger_collapse":trigger_collapse,"collapse_similarity_threshold":.85})
    return result

def aggregate(rows,diversity,labels):
    comparison={};transitions=[]
    for r in rows:
        lab=labels.get(r["sample_id"]); 
        if lab:r.update({k:lab[k] for k in ("generated_primary_situation","generated_secondary_situation")})
    for c in CONDITIONS:
        xs=[r for r in rows if r["condition"]==c];qs=[r["quality"] for r in xs];ds=[d for d in diversity if d["condition"]==c]
        source_a=sum(r.get("generated_primary_situation")==r["situation_a"] for r in xs);source_b=sum(r.get("generated_primary_situation")==r["situation_b"] for r in xs);neither=sum(r.get("generated_primary_situation") not in (r["situation_a"],r["situation_b"]) for r in xs)
        sec_overlap=sum(bool({r.get("generated_primary_situation"),r.get("generated_secondary_situation")}-{None}) and bool(({r.get("generated_primary_situation"),r.get("generated_secondary_situation")}-{None}) & ({r["situation_a"],r.get("situation_a_secondary"),r["situation_b"],r.get("situation_b_secondary")}-{None})) for r in xs)
        comparison[c]={"samples":len(xs),**{f"mean_{k}":mean([q[k] for q in qs]) for k in ("context_a_utilization","context_b_utilization","interaction_validity","joint_dependency","emergence","naturalness")},"strong_multi_context_rate":mean([q["strong_multi_context"] for q in qs]),**{f"{k}_rate":mean([q[k] for q in qs]) for k in ("recap_failure","source_echo_failure","unsupported_major_fact","unsupported_causality","unsupported_tension","one_context_only_failure")},"trigger_collapse_rate":mean([d["trigger_collapse"] for d in ds]),"average_unique_trigger_families":mean([d["unique_trigger_family_count"] for d in ds]),"average_pairwise_trigger_similarity":mean([d["mean_trigger_similarity"] for d in ds]),"average_pairwise_worry_similarity":mean([d["mean_worry_similarity"] for d in ds]),"primary_equals_a_rate":source_a/len(xs) if xs else None,"primary_equals_b_rate":source_b/len(xs) if xs else None,"primary_neither_rate":neither/len(xs) if xs else None,"inclusive_source_overlap_rate":sec_overlap/len(xs) if xs else None}
        for r in xs:transitions.append({"condition":c,"situation_a":r["situation_a"],"situation_b":r["situation_b"],"generated_primary_situation":r.get("generated_primary_situation"),"generated_secondary_situation":r.get("generated_secondary_situation")})
    return comparison,transitions

def render_report(path,pairs,rows,comparison):
    metrics=["mean_context_a_utilization","mean_context_b_utilization","mean_interaction_validity","mean_joint_dependency","mean_emergence","mean_naturalness","strong_multi_context_rate","recap_failure_rate","source_echo_failure_rate","unsupported_major_fact_rate","unsupported_causality_rate","unsupported_tension_rate","one_context_only_failure_rate","trigger_collapse_rate","average_unique_trigger_families","average_pairwise_trigger_similarity","average_pairwise_worry_similarity","primary_equals_a_rate","primary_equals_b_rate","primary_neither_rate","inclusive_source_overlap_rate"]
    lines=["# Context Generation Source-Echo Ablation v1","","## 1. 실험 목적","","동일 A/B에서 RAW_ONLY, RAW_PLUS_SITUATION, LATENT_COMPOSITION을 비교한다. Pair-level Composition Judge는 gate로 사용하지 않았다.","","## 2. 조건","","- RAW_ONLY: 원문만 제공","- RAW_PLUS_SITUATION: 과거 source situation을 비-target 참고 신호로 제공","- LATENT_COMPOSITION: latent goal/constraint/state와 interaction scaffold 중심 생성, raw는 grounding reference","",f"## 3. 규모\n\n- pairs: {len(pairs)}\n- samples: {len(rows)}\n- conditions: 3 × candidates: 3","","## 4. Condition comparison","","| metric | RAW_ONLY | RAW_PLUS_SITUATION | LATENT_COMPOSITION |","|---|---:|---:|---:|"]
    for m in metrics:
        vals=[]
        for c in CONDITIONS:
            v=comparison[c][m];vals.append("—" if v is None else (f"{v:.3f}"))
        lines.append(f"| {m} | {' | '.join(vals)} |")
    lines += ["","## 5. Source echo / trigger collapse","",f"- source echo: RAW {pct(comparison['RAW_ONLY']['source_echo_failure_rate'])}, RAW+Situation {pct(comparison['RAW_PLUS_SITUATION']['source_echo_failure_rate'])}, Latent {pct(comparison['LATENT_COMPOSITION']['source_echo_failure_rate'])}",f"- trigger collapse: RAW {pct(comparison['RAW_ONLY']['trigger_collapse_rate'])}, RAW+Situation {pct(comparison['RAW_PLUS_SITUATION']['trigger_collapse_rate'])}, Latent {pct(comparison['LATENT_COMPOSITION']['trigger_collapse_rate'])}","","## 6. Generated situation","","Generated situation은 사후 blind v2 Understanding 결과이며 quality gate가 아니다.",""]
    for c in CONDITIONS:
        dist=Counter(r.get("generated_primary_situation") for r in rows if r["condition"]==c)
        lines += [f"### {c}","",", ".join(f"{k}: {v}" for k,v in dist.most_common()),""]
    transitions=Counter((r["situation_a"],r["situation_b"],r.get("generated_primary_situation")) for r in rows)
    lines += ["### Frequent source → generated transitions","","| Source A | Source B | Generated primary | n |","|---|---|---|---:|"]
    for (sa,sb,g),n in transitions.most_common(15):lines.append(f"| {sa} | {sb} | {g} | {n} |")
    good=max(rows,key=lambda r:(r["quality"]["strong_multi_context"],r["quality"]["joint_dependency"],r["quality"]["emergence"],r["quality"]["naturalness"]))
    bad=max(rows,key=lambda r:(r["quality"]["source_echo_failure"],r["quality"]["one_context_only_failure"],not r["quality"]["strong_multi_context"]))
    lines += ["","## 7. Representative good / bad", "",f"### Good — `{good['sample_id']}`", "",f"- Trigger: {good['trigger']}",f"- C: {good['current_worry']}",f"- Judge: strong={good['quality']['strong_multi_context']}, joint={good['quality']['joint_dependency']}, emergence={good['quality']['emergence']}","",f"### Bad/failure — `{bad['sample_id']}`","",f"- Trigger: {bad['trigger']}",f"- C: {bad['current_worry']}",f"- Flags: echo={bad['quality']['source_echo_failure']}, one-context={bad['quality']['one_context_only_failure']}, recap={bad['quality']['recap_failure']}","","## 8. Side-by-side examples",""]
    for stratum in ("H2_OLD0","H2_OLD1","H01_OLD2"):
        p=next((x for x in pairs if x["selection_stratum"]==stratum),None)
        if not p:continue
        lines += [f"### {stratum} — `{p['pair_id']}`","",f"**Context A:** {p['context_a']}","",f"**Context B:** {p['context_b']}",""]
        for c in CONDITIONS:
            r=next(x for x in rows if x["pair_id"]==p["pair_id"] and x["condition"]==c and x["candidate_index"]==1);lines += [f"**{c}** — {r['trigger']}","",f"> {r['current_worry']}",""]
    lines += ["## 9. 다음 단계","","Blinded human review로 source echo와 naturalness를 calibration하고, self-judge 결과만으로 condition winner를 확정하지 않는다."]
    atomic_text(path,"\n".join(lines)+"\n")

def render_review(path,rows,seed):
    rng=random.Random(seed); shuffled=list(rows);rng.shuffle(shuffled);blind=[];manifest=[]
    for i,r in enumerate(shuffled,1):
        bid=f"AB{i:03d}-{hashlib.sha1(r['sample_id'].encode()).hexdigest()[:6]}";blind.append({"sample_id":bid,"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"],"current_worry":r["current_worry"]});manifest.append({"sample_id":bid,"source_sample_id":r["sample_id"],"pair_id":r["pair_id"],"condition":r["condition"]})
    data=json.dumps(blind,ensure_ascii=False).replace("</","<\\/")
    tpl='''<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>Blind Context Generation Review</title><style>body{max-width:1200px;margin:auto;background:#0c1220;color:#eef3ff;font:14px/1.5 system-ui;padding:18px}.card{background:#172138;border:1px solid #3a4c70;border-radius:9px;padding:15px;margin:14px}.ab{display:grid;grid-template-columns:1fr 1fr;gap:9px}.ctx{background:#0d1527;padding:10px}select,textarea,button{margin:3px;padding:5px}textarea{width:100%;min-height:50px}@media(max-width:700px){.ab{grid-template-columns:1fr}}</style></head><body><h1>Blind A/B/C review</h1><p>condition과 Judge 결과는 숨겨져 있습니다.</p><div id="r"></div><button id="save">CSV export</button><script>const D=__DATA__,K=['a_utilization','b_utilization','joint_dependency','emergence','source_echo','naturalness'],e=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));document.querySelector('#r').innerHTML=D.map((x,i)=>`<div class="card"><b>${i+1}/${D.length} · ${e(x.sample_id)}</b><div class="ab"><div class="ctx"><b>A</b><p>${e(x.context_a)}</p></div><div class="ctx"><b>B</b><p>${e(x.context_b)}</p></div></div><p><b>Trigger</b> ${e(x.trigger)}</p><p><b>Current C</b> ${e(x.current_worry)}</p>${K.map(k=>`${k} <select data-i="${x.sample_id}" data-k="${k}"><option></option><option>0</option><option>1</option><option>2</option></select>`).join('<br>')}<br>overall_usable <select data-i="${x.sample_id}" data-k="overall_usable"><option></option><option>YES</option><option>NO</option></select><textarea data-i="${x.sample_id}" data-k="comment" placeholder="comment"></textarea></div>`).join('');document.querySelector('#save').onclick=()=>{const H=['sample_id',...K,'overall_usable','comment'],L=[H,...D.map(x=>[x.sample_id,...H.slice(1).map(k=>document.querySelector(`[data-i="${x.sample_id}"][data-k="${k}"]`).value)])],q=x=>'"'+String(x).replaceAll('"','""')+'"',b=new Blob([L.map(r=>r.map(q).join(',')).join('\n')],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='context_generation_ablation_human.csv';a.click()};</script></body></html>'''
    atomic_text(path,tpl.replace("__DATA__",data));return manifest

def render_condition_dashboard(path,pairs,rows,latents,comparison,diversity):
    payload=json.dumps({"pairs":pairs,"rows":rows,"latents":latents,"comparison":comparison,"diversity":diversity},ensure_ascii=False).replace("</","<\\/")
    template='''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Context Generation A/B/C Comparison</title><style>
:root{--bg:#09101e;--panel:#141e33;--panel2:#0d1729;--line:#34476c;--ink:#eff4ff;--muted:#9facc7;--raw:#5fc0ff;--sit:#d5a6ff;--lat:#60d7a5;--bad:#ff7a88}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui}header{position:sticky;top:0;z-index:10;padding:14px 22px;background:#09101eee;border-bottom:1px solid var(--line);display:flex;gap:14px;align-items:center}select{min-width:380px;max-width:70vw;padding:8px;background:var(--panel);color:var(--ink);border:1px solid var(--line)}main{max-width:1900px;margin:auto;padding:18px}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.metric,.source,.latent,.condition,.candidate{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:13px}.source-grid,.latent-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}.conditions{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;align-items:start}.condition.raw{border-top:4px solid var(--raw)}.condition.situation{border-top:4px solid var(--sit)}.condition.latent{border-top:4px solid var(--lat)}.candidate{background:var(--panel2);margin:10px 0}.candidate.bad{border-color:var(--bad)}h1,h2,h3,p{margin-top:0}.worry{font-size:15px;white-space:pre-wrap}.trigger{color:#d9e3fb}.badge{display:inline-block;padding:2px 7px;margin:2px;border-radius:10px;background:#283958}.bad-badge{background:#6a2935}.muted{color:var(--muted)}.quality{display:grid;grid-template-columns:repeat(3,1fr);gap:4px;font-size:12px}.trace{border-top:1px dashed var(--line);padding-top:8px}.condition-summary{font-size:12px;color:var(--muted)}@media(max-width:1100px){.conditions{grid-template-columns:1fr}.metrics,.source-grid,.latent-grid{grid-template-columns:1fr}select{min-width:0;width:100%}header{align-items:flex-start;flex-direction:column}}</style></head><body><header><b>Context Generation · Condition Side-by-side</b><select id="pair"></select></header><main><div id="top"></div><div id="content"></div></main><script>
const D=__DATA__,C=['RAW_ONLY','RAW_PLUS_SITUATION','LATENT_COMPOSITION'],E=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),sel=document.querySelector('#pair');sel.innerHTML=D.pairs.map((p,i)=>`<option value="${E(p.pair_id)}">${i+1}. ${E(p.selection_stratum)} · ${E(p.pair_id)} · H${p.human_composition_score}/Old${p.old_composition_score}</option>`).join('');function badges(q){const bad=['recap_failure','source_echo_failure','unsupported_major_fact','unsupported_causality','unsupported_tension','one_context_only_failure'].filter(k=>q[k]);return `<span class="badge">strong ${q.strong_multi_context?'YES':'NO'}</span>`+bad.map(x=>`<span class="badge bad-badge">${E(x)}</span>`).join('')}function candidate(r){const q=r.quality,bad=!q.strong_multi_context;return `<article class="candidate ${bad?'bad':''}"><h3>Candidate ${r.candidate_index} <span class="badge">${E(r.trigger_family)}</span></h3><p class="trigger"><b>Trigger</b><br>${E(r.trigger)}</p><p class="worry"><b>Current Worry C</b><br>${E(r.current_worry)}</p><div>${badges(q)}</div><div class="quality"><span>A ${q.context_a_utilization}</span><span>B ${q.context_b_utilization}</span><span>Interaction ${q.interaction_validity}</span><span>Joint ${q.joint_dependency}</span><span>Emergence ${q.emergence}</span><span>Natural ${q.naturalness}</span><span>Trigger ${q.trigger_plausibility}</span></div><p><span class="badge">Generated P: ${E(r.generated_primary_situation)}</span><span class="badge">S: ${E(r.generated_secondary_situation)}</span></p><details><summary>Trace / Judge reason</summary><p class="trace"><b>A contribution</b> ${E(r.generation_trace?.context_a_contribution)}<br><b>B contribution</b> ${E(r.generation_trace?.context_b_contribution)}<br><b>Interaction</b> ${E(r.generation_trace?.interaction)}</p><p class="muted">${E(q.reason)}</p></details></article>`}function render(){const id=sel.value,p=D.pairs.find(x=>x.pair_id===id),lat=D.latents[id],rows=D.rows.filter(x=>x.pair_id===id),div=new Map(D.diversity.filter(x=>x.pair_id===id).map(x=>[x.condition,x]));document.querySelector('#top').innerHTML=`<div class="metrics"><div class="metric"><b>${E(p.selection_stratum)}</b><span class="muted">Human ${p.human_composition_score} · Old Judge ${p.old_composition_score} · Temporal ${p.temporal_score}</span></div><div class="metric"><b>Similarity ${Number(p.similarity).toFixed(3)}</b><span class="muted">${E(p.similarity_bin)}</span></div><div class="metric"><b>Source situations</b><span class="muted">A ${E(p.situation_a)} · B ${E(p.situation_b)}</span></div></div><div class="source-grid"><section class="source"><h2>Context A</h2><p class="worry">${E(p.context_a)}</p><span class="badge">${E(p.situation_a)}</span></section><section class="source"><h2>Context B</h2><p class="worry">${E(p.context_b)}</p><span class="badge">${E(p.situation_b)}</span></section></div><div class="latent-grid"><section class="latent"><h3>Latent A</h3><p>Need: ${E(lat?.latent_a?.goal_or_need)}<br>Pressure: ${E(lat?.latent_a?.constraint_or_pressure)}<br>State: ${E(lat?.latent_a?.state)}</p></section><section class="latent"><h3>Latent B / Interaction</h3><p>Need: ${E(lat?.latent_b?.goal_or_need)}<br>Pressure: ${E(lat?.latent_b?.constraint_or_pressure)}<br>State: ${E(lat?.latent_b?.state)}</p><span class="badge">${E(lat?.interaction_mechanism)}</span></section></div>`;document.querySelector('#content').innerHTML=`<div class="conditions">${C.map((c,i)=>{const ds=div.get(c),m=D.comparison[c],cls=i===0?'raw':i===1?'situation':'latent';return `<section class="condition ${cls}"><h2>${E(c)}</h2><p class="condition-summary">overall strong ${(m.strong_multi_context_rate*100).toFixed(1)}% · echo ${(m.source_echo_failure_rate*100).toFixed(1)}%<br>this pair trigger sim ${Number(ds?.mean_trigger_similarity).toFixed(3)} · worry sim ${Number(ds?.mean_worry_similarity).toFixed(3)} · collapse ${ds?.trigger_collapse?'YES':'NO'}</p>${rows.filter(x=>x.condition===c).sort((a,b)=>a.candidate_index-b.candidate_index).map(candidate).join('')}</section>`}).join('')}</div>`}sel.onchange=render;render();</script></body></html>'''
    atomic_text(path,template.replace("__DATA__",payload))

def main():
    a=args_parse();out=a.output_dir.resolve()
    if out.exists() and not a.resume and any(out.iterdir()):raise FileExistsError(f"Refusing to overwrite existing experiment: {out}; use --resume")
    out.mkdir(parents=True,exist_ok=True);pairs=load_pairs(a.base_pilot_dir.resolve(),a.source_dir.resolve(),a.num_pairs);write_json(out/"selected_pairs.json",pairs);failed=[]
    if a.skip_inference:
        lat={r["pair_id"]:r for r in read_jsonl(out/"latent_abstractions.jsonl")};generated=read_jsonl(out/"generations.jsonl");judged=read_jsonl(out/"quality_judgments.jsonl");labels={r["sample_id"]:r for r in read_jsonl(out/"generated_situation_labels.jsonl")}
    else:
        gen=model(a.ollama_url,a.generation_model);judge=gen if a.judge_model==a.generation_model else model(a.ollama_url,a.judge_model);label=gen if a.label_model==a.generation_model else model(a.ollama_url,a.label_model)
        lat=latent_stage(pairs,out/"latent_abstractions.jsonl",gen,a.resume,a.seed,failed);generated=generation_stage(pairs,lat,out/"generations.jsonl",gen,a,failed);judged=quality_stage(generated,out/"quality_judgments.jsonl",judge,a,failed);labels=label_stage(judged,out/"generated_situation_labels.jsonl",label,a,failed)
    diversity=read_jsonl(out/"within_pair_diversity.jsonl") if a.skip_inference and (out/"within_pair_diversity.jsonl").exists() else diversity_stage(judged,a);comparison,transitions=aggregate(judged,diversity,labels);write_jsonl(out/"within_pair_diversity.jsonl",diversity);write_json(out/"condition_comparison.json",comparison);write_jsonl(out/"situation_transitions.jsonl",transitions);write_jsonl(out/"final_samples.jsonl",judged);write_jsonl(out/"failed_rows.jsonl",failed)
    stats={"pairs":len(pairs),"samples":len(judged),"expected_samples":len(pairs)*3*a.candidates_per_condition,"condition_comparison":comparison,"failures":len(failed),"configuration":{k:str(v) if isinstance(v,Path) else v for k,v in vars(a).items()}};write_json(out/"pilot_statistics.json",stats);render_report(a.report.resolve(),pairs,judged,comparison);manifest=render_review(out/"human_review.html",judged,a.seed+77);write_json(out/"human_review_manifest.json",manifest);render_condition_dashboard(out/"condition_comparison_review.html",pairs,judged,lat,comparison,diversity);print(json.dumps(stats,ensure_ascii=False,indent=2));print(f"[REPORT] {a.report.resolve()}");print(f"[HUMAN REVIEW] {out/'human_review.html'}");print(f"[CONDITION REVIEW] {out/'condition_comparison_review.html'}");return 0

if __name__=="__main__":raise SystemExit(main())
