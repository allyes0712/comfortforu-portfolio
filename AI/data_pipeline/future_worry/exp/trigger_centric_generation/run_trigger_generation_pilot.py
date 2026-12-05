#!/usr/bin/env python3
"""Trigger-centric future worry pilot; all artifacts live in a new experiment."""
from __future__ import annotations
import argparse,hashlib,json,math,os,random,sys,time
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any
HERE=Path(__file__).resolve().parent;PIPELINE_ROOT=HERE.parents[2];AI_ROOT=PIPELINE_ROOT.parent
sys.path[:0]=[str(PIPELINE_ROOT),str(AI_ROOT/"finetuning/src"),str(PIPELINE_ROOT/"future_worry/context_composition_generation"),str(PIPELINE_ROOT/"future_worry/temporal_grouping")]
from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator
from worry_model.pipeline import build_prompt,parse_and_validate
from worry_model.schema_v2 import SITUATION_LABELS
from run_composition_generation_pilot import read_jsonl,write_json,write_jsonl,append_jsonl,atomic_text,fill_prompt,prompt_hash
from run_temporal_similarity_grouping import embed_ollama

CONDITIONS=("DIRECT_TRIGGER","DIVERSIFIED_TRIGGER");DISTANCES=("DIRECT_CONTINUATION","ADJACENT_EVENT","CROSS_SITUATION_EVENT")
FLAGS_T=("unsupported_major_event","persona_contradiction","source_recap_trigger","implausible_jump")
FLAGS_C=("recap_failure","redundant_failure","forced_connection","unsupported_major_fact","contradiction")
def parse_args():
 p=argparse.ArgumentParser();p.add_argument("--pair-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_composition_generation_pilot_15");p.add_argument("--source-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_dual_axis_pilot_10");p.add_argument("--persona-panel",type=Path,default=AI_ROOT/"data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl");p.add_argument("--output-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_trigger_generation_ablation_v1_15");p.add_argument("--report",type=Path,default=AI_ROOT/"experiments/trigger_generation_ablation_v1.md");p.add_argument("--num-pairs",type=int,default=15);p.add_argument("--temperature",type=float,default=.9);p.add_argument("--generation-model",default="gemma4:26b");p.add_argument("--trigger-judge-model",default="gemma4:26b");p.add_argument("--worry-judge-model",default="gemma4:26b");p.add_argument("--label-model",default="gemma4:26b");p.add_argument("--embedding-model",default="qwen3-embedding:8b");p.add_argument("--ollama-url",default="http://127.0.0.1:11434");p.add_argument("--seed",type=int,default=3407);p.add_argument("--resume",action="store_true");p.add_argument("--skip-inference",action="store_true");return p.parse_args()
def model(a,n):return OllamaTextGenerator({"name_or_path":n,"ollama_url":a.ollama_url.rstrip("/")+"/api/generate","timeout_seconds":600,"enable_thinking":False})
def ident(tag,path,extra=""):return f"{tag}:{prompt_hash(path)}:{extra}"
def mean(x):return sum(x)/len(x) if x else None
def load_pairs(a):
 ps=json.loads((a.pair_dir/"selected_pairs.json").read_text(encoding="utf-8"))[:a.num_pairs];nodes={x["node_id"]:x for x in read_jsonl(a.source_dir/"atomic_worries.jsonl")};panel={}
 for x in read_jsonl(a.persona_panel):panel.setdefault(x["persona_id"],x["persona_summary"])
 out=[]
 for p in ps:
  am=nodes[p["node_a"]]["metadata"];bm=nodes[p["node_b"]]["metadata"];out.append({**p,"persona_summary":panel[p["persona_id"]],"situation_a":am.get("predicted_situation_primary"),"situation_a_secondary":am.get("predicted_situation_secondary"),"situation_b":bm.get("predicted_situation_primary"),"situation_b_secondary":bm.get("predicted_situation_secondary")})
 return out
def parse_trigger(raw,distance):
 v=extract_json_object(raw);t=v.get("trigger");rat=v.get("trigger_rationale")
 if not isinstance(t,str) or not t.strip() or not isinstance(v.get("proposed_event_domain"),str) or not isinstance(rat,dict):raise ValueError("invalid trigger output")
 return {"trigger_distance":distance,"reported_trigger_distance":v.get("trigger_distance"),"proposed_event_domain":v["proposed_event_domain"],"trigger":t.strip(),"trigger_rationale":rat}
def trigger_generation(pairs,path,g,a,failed):
 pp=HERE/"trigger_generator_prompt.md";iid=ident("trigger_gen_v1",pp,f"{a.generation_model}:{a.temperature}");old=read_jsonl(path) if a.resume and path.exists() else [];cache={x["trigger_id"]:x for x in old if x.get("generator_identity")==iid}
 if not a.resume:write_jsonl(path,[])
 for pi,p in enumerate(pairs):
  specs=[("DIRECT_TRIGGER",d+1,"DIRECT_CONTINUATION") for d in range(3)]+[("DIVERSIFIED_TRIGGER",d+1,dist) for d,dist in enumerate(DISTANCES)]
  for cond,k,dist in specs:
   tid=f"{p['pair_id']}:{cond}:t{k}";seed=a.seed+pi*1000+(0 if cond=="DIRECT_TRIGGER" else 500)+k
   if tid in cache:continue
   rules="A/B의 직접적 후속 episode를 만든다. 세 candidate는 서로 다른 실제 사건이어야 한다." if cond=="DIRECT_TRIGGER" else "Situation A/B를 target이 아닌 event-space diversity scaffold로만 사용한다. 지정 distance를 엄격히 따른다."
   sb="" if cond=="DIRECT_TRIGGER" else f"SOURCE SITUATION A (past only): {p['situation_a']} / {p.get('situation_a_secondary')}\nSOURCE SITUATION B (past only): {p['situation_b']} / {p.get('situation_b_secondary')}"
   prompt=fill_prompt(pp,{"trigger_condition":cond,"trigger_distance":dist,"candidate_index":str(k),"condition_rules":rules,"persona":p["persona_summary"],"context_a":p["context_a"],"context_b":p["context_b"],"situation_block":sb})
   try:
    row={**p,"trigger_id":tid,"trigger_condition":cond,"candidate_index":k,**parse_trigger(g.generate(prompt,max_new_tokens=800,temperature=a.temperature,seed=seed),dist),"generator_model":a.generation_model,"temperature":a.temperature,"seed":seed,"generator_identity":iid};append_jsonl(path,row);cache[tid]=row;print(f"[TRIGGER {len(cache)}/{len(pairs)*6}] {tid}",flush=True)
   except Exception as e:failed.append({"stage":"TRIGGER_GENERATION","trigger_id":tid,"error":repr(e)})
 return [cache[f"{p['pair_id']}:{c}:t{k}"] for p in pairs for c in CONDITIONS for k in range(1,4) if f"{p['pair_id']}:{c}:t{k}" in cache]
def parse_tjudge(raw):
 v=extract_json_object(raw);dims=("trigger_plausibility","persona_consistency","contextual_continuity","trigger_novelty")
 if any(v.get(k) not in (0,1,2) for k in dims) or any(not isinstance(v.get(k),bool) for k in FLAGS_T):raise ValueError("invalid trigger judgment")
 valid=all(v[k]>=1 for k in dims) and not any(v[k] for k in FLAGS_T);return {**{k:v[k] for k in dims},**{k:v[k] for k in FLAGS_T},"model_valid_trigger":v.get("valid_trigger"),"valid_trigger":valid,"failure_reasons":v.get("failure_reasons",[]),"reason":str(v.get("reason") or "")}
def trigger_judge(rows,path,g,a,failed):
 pp=HERE/"trigger_judge_prompt.md";iid=ident("trigger_judge_v1",pp,a.trigger_judge_model);old=read_jsonl(path) if a.resume and path.exists() else [];cache={x["trigger_id"]:x for x in old if x.get("judge_identity")==iid}
 if not a.resume:write_jsonl(path,[])
 for i,r in enumerate(rows):
  if r["trigger_id"] in cache:continue
  try:
   q=fill_prompt(pp,{"persona":r["persona_summary"],"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"]});x={**r,"trigger_quality":parse_tjudge(g.generate(q,max_new_tokens=600,temperature=0,seed=a.seed+100000+i)),"trigger_judge_model":a.trigger_judge_model,"judge_identity":iid};append_jsonl(path,x);cache[r["trigger_id"]]=x;print(f"[TRIGGER JUDGE {len(cache)}/{len(rows)}]",flush=True)
  except Exception as e:failed.append({"stage":"TRIGGER_JUDGE","trigger_id":r["trigger_id"],"error":repr(e)})
 return [cache[r["trigger_id"]] for r in rows if r["trigger_id"] in cache]
def parse_worry(raw):
 v=extract_json_object(raw)
 if not isinstance(v.get("current_worry"),str) or not v["current_worry"].strip() or not isinstance(v.get("memory_trace"),dict):raise ValueError("invalid worry")
 return {"current_worry":v["current_worry"].strip(),"memory_trace":v["memory_trace"]}
def worry_generation(rows,path,g,a,failed):
 pp=HERE/"current_worry_generator_prompt.md";iid=ident("trigger_worry_gen_v1",pp,f"{a.generation_model}:{a.temperature}");old=read_jsonl(path) if a.resume and path.exists() else [];cache={x["trigger_id"]:x for x in old if x.get("generator_identity")==iid}
 if not a.resume:write_jsonl(path,[])
 valid=[r for r in rows if r["trigger_quality"]["valid_trigger"]]
 for i,r in enumerate(valid):
  if r["trigger_id"] in cache:continue
  try:
   q=fill_prompt(pp,{"persona":r["persona_summary"],"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"]});x={**r,"sample_id":r["trigger_id"]+":C",**parse_worry(g.generate(q,max_new_tokens=700,temperature=a.temperature,seed=a.seed+200000+i)),"worry_generator_model":a.generation_model,"generator_identity":iid};append_jsonl(path,x);cache[r["trigger_id"]]=x;print(f"[WORRY {len(cache)}/{len(valid)}]",flush=True)
  except Exception as e:failed.append({"stage":"WORRY_GENERATION","trigger_id":r["trigger_id"],"error":repr(e)})
 return [cache[r["trigger_id"]] for r in valid if r["trigger_id"] in cache]
def parse_cjudge(raw):
 v=extract_json_object(raw);dims=("context_a_relevance","context_b_relevance","trigger_connection","context_consistency","emergence","naturalness")
 if any(v.get(k) not in (0,1,2) for k in dims) or any(not isinstance(v.get(k),bool) for k in FLAGS_C):raise ValueError("invalid C judgment")
 valid=v["trigger_connection"]>=1 and v["context_consistency"]>=1 and v["emergence"]>=1 and v["naturalness"]>=1 and (v["context_a_relevance"]>=1 or v["context_b_relevance"]>=1) and not any(v[k] for k in FLAGS_C);return {**{k:v[k] for k in dims},**{k:v[k] for k in FLAGS_C},"model_overall_valid":v.get("overall_valid"),"overall_valid":valid,"failure_reasons":v.get("failure_reasons",[]),"reason":str(v.get("reason") or "")}
def worry_judge(rows,path,g,a,failed):
 pp=HERE/"current_worry_judge_prompt.md";iid=ident("future_worry_judge_v1",pp,a.worry_judge_model);old=read_jsonl(path) if a.resume and path.exists() else [];cache={x["sample_id"]:x for x in old if x.get("judge_identity")==iid}
 if not a.resume:write_jsonl(path,[])
 for i,r in enumerate(rows):
  if r["sample_id"] in cache:continue
  try:
   q=fill_prompt(pp,{"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"],"current_worry":r["current_worry"]});x={**r,"worry_quality":parse_cjudge(g.generate(q,max_new_tokens=650,temperature=0,seed=a.seed+300000+i)),"worry_judge_model":a.worry_judge_model,"judge_identity":iid};append_jsonl(path,x);cache[r["sample_id"]]=x;print(f"[WORRY JUDGE {len(cache)}/{len(rows)}]",flush=True)
  except Exception as e:failed.append({"stage":"WORRY_JUDGE","sample_id":r["sample_id"],"error":repr(e)})
 return [cache[r["sample_id"]] for r in rows if r["sample_id"] in cache]
def label(rows,path,g,a,failed):
 iid=f"v2:{a.label_model}";old=read_jsonl(path) if a.resume and path.exists() else [];cache={x["sample_id"]:x for x in old if x.get("label_identity")==iid}
 if not a.resume:write_jsonl(path,[])
 for i,r in enumerate(rows):
  if r["sample_id"] in cache:continue
  for attempt in range(3):
   try:
    z=parse_and_validate("v2","understanding",g.generate(build_prompt("v2","understanding",r["current_worry"]),max_new_tokens=600,temperature=0,seed=a.seed+400000+i+attempt*1000));s=(z.get("payload") or {}).get("situation") or {};ok=s.get("primary") in SITUATION_LABELS and (s.get("secondary") is None or s.get("secondary") in SITUATION_LABELS)
    if not ok:raise ValueError(z["errors"])
    x={"sample_id":r["sample_id"],"generated_primary_situation":s["primary"],"generated_secondary_situation":s["secondary"],"label_identity":iid,"full_understanding_valid":z["valid"],"validation_errors":z["errors"]};append_jsonl(path,x);cache[r["sample_id"]]=x;print(f"[LABEL {len(cache)}/{len(rows)}]",flush=True);break
   except Exception as e:last=e
  if r["sample_id"] not in cache:failed.append({"stage":"LABEL","sample_id":r["sample_id"],"error":repr(last)})
 return cache
def lexical(a,b):
 A=set(a.lower().split());B=set(b.lower().split());return len(A&B)/len(A|B) if A|B else 0
def embed_all(texts,a):
 out=[]
 for i in range(0,len(texts),24):
  for k in range(3):
   try:out+=embed_ollama(texts[i:i+24],a.embedding_model,a.ollama_url);break
   except Exception:
    if k==2:raise
    time.sleep(2*(k+1))
 return out
def cosine(a,b):return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
def diversity(rows,a):
 texts=[r["trigger"] for r in rows]+[r["context_a"] for r in rows]+[r["context_b"] for r in rows];v=embed_all(texts,a);n=len(rows);tv,av,bv=v[:n],v[n:2*n],v[2*n:];idx={r["trigger_id"]:i for i,r in enumerate(rows)};groups=defaultdict(list)
 for r in rows:groups[(r["pair_id"],r["trigger_condition"])].append(r)
 out=[]
 for (pid,c),xs in groups.items():
  sims=[cosine(tv[idx[x["trigger_id"]]],tv[idx[y["trigger_id"]]]) for x,y in combinations(xs,2)];lex=[lexical(x["trigger"],y["trigger"]) for x,y in combinations(xs,2)];src=[max(cosine(tv[idx[x["trigger_id"]]],av[idx[x["trigger_id"]]]),cosine(tv[idx[x["trigger_id"]]],bv[idx[x["trigger_id"]]])) for x in xs];out.append({"pair_id":pid,"trigger_condition":c,"unique_proposed_event_domain_count":len({x["proposed_event_domain"] for x in xs}),"pairwise_embedding_similarity":sims,"mean_embedding_similarity":mean(sims),"pairwise_lexical_similarity":lex,"mean_lexical_similarity":mean(lex),"mean_source_trigger_similarity":mean(src),"trigger_collapse":any(x>=.85 for x in sims)})
 return out
def aggregate(triggers,worries,div):
 def metrics(ts,ws,ds):
  tq=[x["trigger_quality"] for x in ts];cq=[x["worry_quality"] for x in ws];return {"triggers":len(ts),"valid_triggers":sum(x["valid_trigger"] for x in tq),"valid_trigger_rate":mean([x["valid_trigger"] for x in tq]),**{f"mean_{k}":mean([x[k] for x in tq]) for k in ("trigger_plausibility","persona_consistency","contextual_continuity","trigger_novelty")},**{f"{k}_rate":mean([x[k] for x in tq]) for k in FLAGS_T},"generated_worries":len(ws),"overall_valid":sum(x["overall_valid"] for x in cq),"overall_valid_rate":mean([x["overall_valid"] for x in cq]),**{f"mean_{k}":mean([x[k] for x in cq]) for k in ("context_a_relevance","context_b_relevance","trigger_connection","context_consistency","emergence","naturalness")},**{f"{k}_rate":mean([x[k] for x in cq]) for k in FLAGS_C},"end_to_end_usable":sum(x["trigger_quality"]["valid_trigger"] and x["worry_quality"]["overall_valid"] for x in ws),"end_to_end_rate":mean([x["trigger_quality"]["valid_trigger"] and x["worry_quality"]["overall_valid"] for x in ws]),"mean_unique_event_domains":mean([x["unique_proposed_event_domain_count"] for x in ds]),"mean_trigger_similarity":mean([x["mean_embedding_similarity"] for x in ds]),"mean_lexical_similarity":mean([x["mean_lexical_similarity"] for x in ds]),"trigger_collapse_rate":mean([x["trigger_collapse"] for x in ds])}
 cond={c:metrics([x for x in triggers if x["trigger_condition"]==c],[x for x in worries if x["trigger_condition"]==c],[x for x in div if x["trigger_condition"]==c]) for c in CONDITIONS};dist={d:metrics([x for x in triggers if x["trigger_condition"]=="DIVERSIFIED_TRIGGER" and x["trigger_distance"]==d],[x for x in worries if x["trigger_condition"]=="DIVERSIFIED_TRIGGER" and x["trigger_distance"]==d],[]) for d in DISTANCES};return cond,dist
def report(path,pairs,triggers,worries,cond,dist,a):
 lines=["# Trigger Generation Ablation v1","","## 1. 목적","","Composition을 증명하는 대신 persona+past memory에서 plausible future trigger를 만들고, 그 이후의 자연스러운 CURRENT WORRY를 생성한다.","","## 2. 기존 방식과 차이","","- 기존: A/B의 joint dependency를 strong gate로 사용","- 신규: A/B는 trigger 이후 걱정 방식을 개인화하는 memory이며 둘 다 indispensable일 필요 없음", "", "## 3. Conditions","","- DIRECT_TRIGGER: persona+A/B만으로 직접 후속 trigger 3개","- DIVERSIFIED_TRIGGER: source situation을 event-space scaffold로만 사용해 Direct/Adjacent/Cross 각 1개", "",f"- generator/judges same model: {a.generation_model==a.trigger_judge_model==a.worry_judge_model}","","## 4. Condition comparison","","| metric | DIRECT_TRIGGER | DIVERSIFIED_TRIGGER |","|---|---:|---:|"]
 keys=("valid_trigger_rate","mean_trigger_plausibility","mean_persona_consistency","mean_contextual_continuity","mean_trigger_novelty","mean_unique_event_domains","mean_trigger_similarity","trigger_collapse_rate","overall_valid_rate","mean_context_a_relevance","mean_context_b_relevance","mean_trigger_connection","mean_emergence","mean_naturalness","forced_connection_rate","end_to_end_rate")
 for k in keys:lines.append(f"| {k} | {cond['DIRECT_TRIGGER'].get(k)} | {cond['DIVERSIFIED_TRIGGER'].get(k)} |")
 lines += ["","## 5. Distance comparison","","| metric | DIRECT | ADJACENT | CROSS |","|---|---:|---:|---:|"]
 for k in ("valid_trigger_rate","overall_valid_rate","end_to_end_rate","mean_trigger_plausibility","mean_emergence","mean_naturalness","mean_context_a_relevance","mean_context_b_relevance"):lines.append(f"| {k} | {dist[DISTANCES[0]].get(k)} | {dist[DISTANCES[1]].get(k)} | {dist[DISTANCES[2]].get(k)} |")
 lines += ["","## 6. Generated situation transition","","Generated C는 사후 blind v2 Understanding으로 labeling했으며 quality gate에 쓰지 않았다.",""]
 for d in DISTANCES:
  xs=[x for x in worries if x["trigger_condition"]=="DIVERSIFIED_TRIGGER" and x["trigger_distance"]==d];nov=mean([x.get("generated_primary_situation") not in (x["situation_a"],x["situation_b"]) for x in xs]);lines.append(f"- {d}: primary-neither={nov}, distribution={dict(Counter(x.get('generated_primary_situation') for x in xs))}")
 lines += ["","## 7. Side-by-side examples",""]
 for p in pairs[:3]:
  lines += [f"### `{p['pair_id']}`", "",f"**PERSONA:** {p['persona_summary']}","",f"**A:** {p['context_a']}","",f"**B:** {p['context_b']}",""]
  for d in DISTANCES:
   x=next((x for x in worries if x["pair_id"]==p["pair_id"] and x["trigger_condition"]=="DIVERSIFIED_TRIGGER" and x["trigger_distance"]==d),None)
   if x:lines += [f"**{d}** — {x['trigger']}","",f"> {x['current_worry']}",""]
 good=max(worries,key=lambda x:(x["worry_quality"]["overall_valid"],x["trigger_quality"]["valid_trigger"],x["worry_quality"]["emergence"]));bad=min(worries,key=lambda x:(x["worry_quality"]["overall_valid"],x["trigger_quality"]["valid_trigger"],x["worry_quality"]["naturalness"]));cross=[x for x in worries if x["trigger_distance"]=="CROSS_SITUATION_EVENT"];cg=max(cross,key=lambda x:x["worry_quality"]["overall_valid"]);cb=min(cross,key=lambda x:x["worry_quality"]["overall_valid"])
 lines += ["## 8. Representative examples","",f"- Good `{good['sample_id']}`: {good['trigger']} → {good['current_worry']}",f"- Bad `{bad['sample_id']}`: {bad['trigger']} → {bad['current_worry']}",f"- Cross good `{cg['sample_id']}`: {cg['trigger']} → {cg['current_worry']}",f"- Cross bad `{cb['sample_id']}`: {cb['trigger']} → {cb['current_worry']}","","## 9. Recommendation","","Human blind review 후 distance별 scale-up 포함 여부를 확정한다."]
 atomic_text(path,"\n".join(lines)+"\n")
def human_review(path,rows,seed):
 x=list(rows);random.Random(seed).shuffle(x);x=x[:45];blind=[];manifest=[]
 for i,r in enumerate(x,1):
  bid=f"TG{i:03d}-{hashlib.sha1(r['sample_id'].encode()).hexdigest()[:6]}";blind.append({"sample_id":bid,"persona":r["persona_summary"],"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"],"current_worry":r["current_worry"]});manifest.append({"sample_id":bid,"source_sample_id":r["sample_id"],"condition":r["trigger_condition"],"distance":r["trigger_distance"]})
 data=json.dumps(blind,ensure_ascii=False).replace("</","<\\/");tpl='''<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>Blind Trigger Review</title><style>body{max-width:1150px;margin:auto;background:#0b1220;color:#edf3ff;font:14px/1.5 system-ui}.card{background:#172238;border:1px solid #3b4c70;padding:14px;margin:14px;border-radius:9px}.ab{display:grid;grid-template-columns:1fr 1fr;gap:8px}.box{background:#0e1729;padding:10px}select,textarea,button{margin:3px;padding:5px}textarea{width:100%}@media(max-width:700px){.ab{grid-template-columns:1fr}}</style></head><body><h1>Blind Trigger → C Review</h1><div id="r"></div><button id="save">CSV export</button><script>const D=__DATA__,K=['trigger_plausible','persona_consistent','trigger_novel','a_relevance','b_relevance','trigger_to_c_validity','emergence','naturalness'],e=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));document.querySelector('#r').innerHTML=D.map((x,i)=>`<div class="card"><b>${i+1}/${D.length} ${e(x.sample_id)}</b><details><summary>Persona</summary><p>${e(x.persona)}</p></details><div class="ab"><div class="box"><b>A</b><p>${e(x.context_a)}</p></div><div class="box"><b>B</b><p>${e(x.context_b)}</p></div></div><p><b>Trigger</b> ${e(x.trigger)}</p><p><b>C</b> ${e(x.current_worry)}</p>${K.map(k=>`${k}<select data-i="${x.sample_id}" data-k="${k}"><option></option><option>0</option><option>1</option><option>2</option></select>`).join('<br>')}<br>forced_connection<select data-i="${x.sample_id}" data-k="forced_connection"><option></option><option>YES</option><option>NO</option></select><br>overall_usable<select data-i="${x.sample_id}" data-k="overall_usable"><option></option><option>YES</option><option>NO</option></select><textarea data-i="${x.sample_id}" data-k="comment"></textarea></div>`).join('');document.querySelector('#save').onclick=()=>{const H=['sample_id',...K,'forced_connection','overall_usable','comment'],L=[H,...D.map(x=>[x.sample_id,...H.slice(1).map(k=>document.querySelector(`[data-i="${x.sample_id}"][data-k="${k}"]`).value)])],q=x=>'"'+String(x).replaceAll('"','""')+'"',b=new Blob([L.map(r=>r.map(q).join(',')).join('\n')],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='trigger_generation_human.csv';a.click()};</script></body></html>''';atomic_text(path,tpl.replace("__DATA__",data));return manifest
def main():
 a=parse_args();out=a.output_dir.resolve()
 if out.exists() and not a.resume and any(out.iterdir()):raise FileExistsError(f"refusing overwrite: {out}")
 out.mkdir(parents=True,exist_ok=True);pairs=load_pairs(a);write_json(out/"selected_pairs.json",pairs);failed=[]
 if a.skip_inference:
  tg=read_jsonl(out/"triggers.jsonl");tj=read_jsonl(out/"trigger_judgments.jsonl");wg=read_jsonl(out/"current_worries.jsonl");wj=read_jsonl(out/"current_worry_judgments.jsonl");labs={x["sample_id"]:x for x in read_jsonl(out/"situation_labels.jsonl")};div=read_jsonl(out/"trigger_diversity.jsonl")
 else:
  gen=model(a,a.generation_model);tjg=gen if a.trigger_judge_model==a.generation_model else model(a,a.trigger_judge_model);wjg=gen if a.worry_judge_model==a.generation_model else model(a,a.worry_judge_model);lg=gen if a.label_model==a.generation_model else model(a,a.label_model)
  tg=trigger_generation(pairs,out/"triggers.jsonl",gen,a,failed);tj=trigger_judge(tg,out/"trigger_judgments.jsonl",tjg,a,failed);wg=worry_generation(tj,out/"current_worries.jsonl",gen,a,failed);wj=worry_judge(wg,out/"current_worry_judgments.jsonl",wjg,a,failed);labs=label(wj,out/"situation_labels.jsonl",lg,a,failed);div=diversity(tj,a);write_jsonl(out/"trigger_diversity.jsonl",div)
 for x in wj:
  if x["sample_id"] in labs:x.update({k:labs[x["sample_id"]][k] for k in ("generated_primary_situation","generated_secondary_situation")})
 cond,dist=aggregate(tj,wj,div);stats={"pairs":len(pairs),"generated_triggers":len(tg),"valid_triggers":sum(x["trigger_quality"]["valid_trigger"] for x in tj),"generated_worries":len(wj),"end_to_end_usable":sum(x["trigger_quality"]["valid_trigger"] and x["worry_quality"]["overall_valid"] for x in wj),"condition_comparison":cond,"distance_comparison":dist,"failures":len(failed),"configuration":{k:str(v) if isinstance(v,Path) else v for k,v in vars(a).items()}};write_jsonl(out/"final_samples.jsonl",wj);write_json(out/"pilot_statistics.json",stats);write_jsonl(out/"failed_rows.jsonl",failed);report(a.report.resolve(),pairs,tj,wj,cond,dist,a);manifest=human_review(out/"human_review.html",wj,a.seed+9);write_json(out/"human_review_manifest.json",manifest);print(json.dumps(stats,ensure_ascii=False,indent=2));print(f"[REPORT] {a.report.resolve()}\n[HUMAN] {out/'human_review.html'}");return 0
if __name__=="__main__":raise SystemExit(main())
