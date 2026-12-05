#!/usr/bin/env python3
"""WP=2 gated future-event v3 pilot. Never writes to prior experiments."""
from __future__ import annotations
import argparse,hashlib,json,math,random,sys
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
HERE=Path(__file__).resolve().parent;PIPELINE_ROOT=HERE.parents[2];AI_ROOT=PIPELINE_ROOT.parent;V2_CODE=PIPELINE_ROOT/"future_worry/exp/future_event_generation_v2";sys.path.insert(0,str(V2_CODE))
import run_future_event_generation_v2 as v2
v1=v2.v1
TYPES=("MEMORY_CONTINUATION","PERSONA_EVENT");COUNTS={"MEMORY_CONTINUATION":2,"PERSONA_EVENT":3}
RULES={"MEMORY_CONTINUATION":"A/B의 unresolved goal, concrete entity, ongoing relationship, activity, decision, problem 또는 attempt의 직접 다음 episode.","PERSONA_EVENT":"A/B 직접 continuation이 아니며 persona의 기존 life context에서 새 decision, uncertainty, feedback, interruption, opportunity, request, small conflict 또는 change가 생기는 episode."}
T_DIMS=v2.T_DIMS;T_FLAGS=v2.T_FLAGS
C_DIMS=("context_a_relevance","context_b_relevance","trigger_connection","trigger_sufficiency","persona_history_consistency","emergence","naturalness","personalization");C_FLAGS=v2.C_FLAGS
def args():
 p=argparse.ArgumentParser();p.add_argument("--pair-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_composition_generation_pilot_15");p.add_argument("--source-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_dual_axis_pilot_10");p.add_argument("--persona-panel",type=Path,default=AI_ROOT/"data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl");p.add_argument("--v2-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_future_event_generation_v2_15");p.add_argument("--output-dir",type=Path,default=AI_ROOT/"data/experiments/nemotron_future_event_generation_v3_15");p.add_argument("--report",type=Path,default=AI_ROOT/"experiments/future_event_generation_v3.md");p.add_argument("--num-pairs",type=int,default=15);p.add_argument("--temperature",type=float,default=.9);p.add_argument("--generation-model",default="gemma4:26b");p.add_argument("--trigger-judge-model",default="gemma4:26b");p.add_argument("--worry-judge-model",default="gemma4:26b");p.add_argument("--label-model",default="gemma4:26b");p.add_argument("--embedding-model",default="qwen3-embedding:8b");p.add_argument("--ollama-url",default="http://127.0.0.1:11434");p.add_argument("--seed",type=int,default=3407);p.add_argument("--resume",action="store_true");return p.parse_args()
def ident(tag,p,a):return f"{tag}:{v1.prompt_hash(p)}:{a}"
def parse_event(raw,t):
 x=v1.extract_json_object(raw)
 if not isinstance(x.get("trigger"),str) or not x["trigger"].strip() or not isinstance(x.get("event_trace"),dict):raise ValueError("invalid event")
 return {"event_type":t,"reported_event_type":x.get("event_type"),"event_domain":str(x.get("event_domain") or "OTHER"),"persona_field":str(x.get("persona_field") or "기타"),"trigger":x["trigger"].strip(),"event_trace":x["event_trace"]}
def generate(pairs,path,g,a,failed,regen=False,weak=None):
 pp=HERE/("regenerate_trigger_prompt.md" if regen else "trigger_generator_prompt.md");iid=ident("event_regen_v3" if regen else "event_gen_v3",pp,f"{a.generation_model}:{a.temperature}");old=v1.read_jsonl(path) if a.resume and path.exists() else [];cache={x["event_id"]:x for x in old if x.get("generator_identity")==iid}
 if not a.resume:v1.write_jsonl(path,[])
 specs=[]
 if regen:specs=[(x["pair_id"],x["event_type"],x["candidate_index"],x) for x in weak]
 else:specs=[(p["pair_id"],t,k,p) for p in pairs for t in TYPES for k in range(1,COUNTS[t]+1)]
 total=len(specs)
 for i,(pid,t,k,p) in enumerate(specs):
  eid=f"{pid}:{t}:c{k}"+(":regen" if regen else "");
  if eid in cache:continue
  vals={"event_type":t,"event_type_rules":RULES[t],"persona":p["persona_summary"],"context_a":p["context_a"],"context_b":p["context_b"]}
  if regen:vals["previous_trigger"]=p["trigger"]
  else:vals.update(candidate_index=str(k),diversity_rule=("같은 pair의 다른 후보와 다른 persona life domain을 우선 사용한다." if t=="PERSONA_EVENT" else "A/B의 서로 다른 unresolved thread를 우선 탐색한다."))
  try:
   row={**{z:p[z] for z in p if z not in ("trigger_quality",)},"event_id":eid,"candidate_index":k,**parse_event(g.generate(v1.fill_prompt(pp,vals),max_new_tokens=800,temperature=a.temperature,seed=a.seed+(500000 if regen else 0)+i),t),"regenerated":regen,"generator_model":a.generation_model,"temperature":a.temperature,"seed":a.seed+(500000 if regen else 0)+i,"generator_identity":iid};v1.append_jsonl(path,row);cache[eid]=row;print(f"[{'REGEN' if regen else 'EVENT'} {len(cache)}/{total}]",flush=True)
  except Exception as e:failed.append({"stage":"REGEN" if regen else "EVENT","event_id":eid,"error":repr(e)})
 return [cache[f"{pid}:{t}:c{k}"+(":regen" if regen else "")] for pid,t,k,_ in specs if f"{pid}:{t}:c{k}"+(":regen" if regen else "") in cache]
def parse_t(raw):
 x=v1.extract_json_object(raw)
 if any(x.get(k) not in (0,1,2) for k in T_DIMS) or any(not isinstance(x.get(k),bool) for k in T_FLAGS):raise ValueError("invalid trigger judge")
 base=all(x[k]>=1 for k in T_DIMS if k!="worry_potential") and not any(x[k] for k in T_FLAGS);valid=base and x["worry_potential"]==2;high=valid and all(x[k]==2 for k in ("trigger_plausibility","persona_consistency","event_novelty","worry_potential","event_type_fidelity"))
 return {**{k:x[k] for k in T_DIMS},**{k:x[k] for k in T_FLAGS},"valid_trigger":valid,"high_quality_trigger":high,"model_valid_trigger":x.get("valid_trigger"),"failure_reasons":x.get("failure_reasons",[]),"reason":str(x.get("reason") or "")}
def judge_events(rows,path,g,a,failed,tag):
 pp=HERE/"trigger_judge_prompt.md";iid=ident("trigger_judge_v3",pp,a.trigger_judge_model);old=v1.read_jsonl(path) if a.resume and path.exists() else [];cache={x["event_id"]:x for x in old if x.get("judge_identity")==iid}
 if not a.resume:v1.write_jsonl(path,[])
 for i,r in enumerate(rows):
  if r["event_id"] in cache:continue
  try:q=v1.fill_prompt(pp,{"event_type":r["event_type"],"persona":r["persona_summary"],"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"]});x={**r,"trigger_quality":parse_t(g.generate(q,max_new_tokens=700,temperature=0,seed=a.seed+100000+i)),"trigger_judge_model":a.trigger_judge_model,"judge_identity":iid};v1.append_jsonl(path,x);cache[r["event_id"]]=x;print(f"[{tag} JUDGE {len(cache)}/{len(rows)}]",flush=True)
  except Exception as e:failed.append({"stage":tag+"_JUDGE","event_id":r["event_id"],"error":repr(e)})
 return [cache[r["event_id"]] for r in rows if r["event_id"] in cache]
def resolve(original,regen):
 rm={x["event_id"].removesuffix(":regen"):x for x in regen};out=[]
 for x in original:
  q=x["trigger_quality"];base=x["event_id"];r=rm.get(base);final=r if q["worry_potential"]==1 and r else x;wp=q["worry_potential"]
  status="ACCEPT" if final["trigger_quality"]["valid_trigger"] else ("WEAK_TRIGGER" if final["trigger_quality"]["worry_potential"]==1 else "DROP")
  out.append({**final,"original_event_id":base,"original_trigger":x["trigger"],"original_worry_potential":wp,"regenerated":r is not None,"regenerated_trigger":r["trigger"] if r else None,"regenerated_worry_potential":r["trigger_quality"]["worry_potential"] if r else None,"final_trigger_status":status})
 return out
def gen_worries(rows,path,g,a,failed):
 pp=HERE/"current_worry_generator_prompt.md";iid=ident("worry_gen_v3",pp,f"{a.generation_model}:{a.temperature}");old=v1.read_jsonl(path) if a.resume and path.exists() else [];cache={x["original_event_id"]:x for x in old if x.get("worry_generator_identity")==iid};acc=[x for x in rows if x["final_trigger_status"]=="ACCEPT"]
 if not a.resume:v1.write_jsonl(path,[])
 for i,r in enumerate(acc):
  key=r["original_event_id"]
  if key in cache:continue
  try:q=v1.fill_prompt(pp,{"persona":r["persona_summary"],"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"]});z=v1.parse_worry(g.generate(q,max_new_tokens=700,temperature=a.temperature,seed=a.seed+200000+i));x={**r,"sample_id":key+":C",**z,"worry_generator_identity":iid,"worry_generator_model":a.generation_model};v1.append_jsonl(path,x);cache[key]=x;print(f"[WORRY {len(cache)}/{len(acc)}]",flush=True)
  except Exception as e:failed.append({"stage":"WORRY","event_id":key,"error":repr(e)})
 return [cache[x["original_event_id"]] for x in acc if x["original_event_id"] in cache]
def parse_c(raw):
 x=v1.extract_json_object(raw)
 if any(x.get(k) not in (0,1,2) for k in C_DIMS) or any(not isinstance(x.get(k),bool) for k in C_FLAGS):raise ValueError("invalid C judge")
 core=("trigger_connection","trigger_sufficiency","persona_history_consistency","emergence","naturalness","personalization");valid=all(x[k]>=1 for k in core) and not any(x[k] for k in C_FLAGS);high=all(x[k]==2 for k in core) and not any(x[k] for k in C_FLAGS)
 return {**{k:x[k] for k in C_DIMS},**{k:x[k] for k in C_FLAGS},"overall_valid":valid,"high_quality_worry":high,"model_overall_valid":x.get("overall_valid"),"failure_reasons":x.get("failure_reasons",[]),"reason":str(x.get("reason") or "")}
def judge_worries(rows,path,g,a,failed):
 pp=HERE/"current_worry_judge_prompt.md";iid=ident("worry_judge_v3",pp,a.worry_judge_model);old=v1.read_jsonl(path) if a.resume and path.exists() else [];cache={x["sample_id"]:x for x in old if x.get("judge_identity")==iid}
 if not a.resume:v1.write_jsonl(path,[])
 for i,r in enumerate(rows):
  if r["sample_id"] in cache:continue
  try:q=v1.fill_prompt(pp,{"persona":r["persona_summary"],"context_a":r["context_a"],"context_b":r["context_b"],"trigger":r["trigger"],"current_worry":r["current_worry"]});x={**r,"worry_quality":parse_c(g.generate(q,max_new_tokens=750,temperature=0,seed=a.seed+300000+i)),"worry_judge_model":a.worry_judge_model,"judge_identity":iid};v1.append_jsonl(path,x);cache[r["sample_id"]]=x;print(f"[C JUDGE {len(cache)}/{len(rows)}]",flush=True)
  except Exception as e:failed.append({"stage":"C_JUDGE","sample_id":r["sample_id"],"error":repr(e)})
 return [cache[r["sample_id"]] for r in rows if r["sample_id"] in cache]
def entropy(vals):
 n=len(vals);return -sum((c/n)*math.log2(c/n) for c in Counter(vals).values()) if n else None
def cosine(a,b):return v1.cosine(a,b)
def analyses(final,original,a):
 persona=[x for x in final if x["event_type"]=="PERSONA_EVENT"];groups=defaultdict(list)
 for x in persona:groups[x["pair_id"]].append(x)
 texts=[x["trigger"] for x in persona]+[x["current_worry"] for x in persona];vec=v1.embed_all(texts,a) if texts else [];n=len(persona);idx={x["sample_id"]:i for i,x in enumerate(persona)};div=[]
 for pid,xs in groups.items():
  pairs=list(combinations(xs,2));ts=[cosine(vec[idx[x["sample_id"]]],vec[idx[y["sample_id"]]]) for x,y in pairs];cs=[cosine(vec[n+idx[x["sample_id"]]],vec[n+idx[y["sample_id"]]]) for x,y in pairs];div.append({"pair_id":pid,"unique_event_domains":len({x["event_domain"] for x in xs}),"mean_trigger_similarity":v1.mean(ts),"mean_worry_similarity":v1.mean(cs),"unique_situations":len({x.get("generated_primary_situation") for x in xs}),"trigger_collapse":any(z>=.85 for z in ts)})
 fields=Counter(x.get("persona_field","기타") for x in original if x["event_type"]=="PERSONA_EVENT")
 return div,fields
def posthoc_v2(a):
 rows=[x for x in v1.read_jsonl(a.v2_dir/"final_samples.jsonl") if x["event_type"] in ("PERSONA_EVENT","NOVEL_LIFE_EVENT")];texts=[x["trigger"] for x in rows];vec=v1.embed_all(texts,a);by={t:[i for i,x in enumerate(rows) if x["event_type"]==t] for t in ("PERSONA_EVENT","NOVEL_LIFE_EVENT")}
 def av(ix,jx,same=False):return v1.mean([cosine(vec[i],vec[j]) for i in ix for j in jx if not same or i<j])
 pi,ni=by["PERSONA_EVENT"],by["NOVEL_LIFE_EVENT"];ps=av(pi,pi,True);ns=av(ni,ni,True);bt=av(pi,ni);return {"persona_within_similarity":ps,"novel_within_similarity":ns,"between_similarity":bt,"between_difference_smaller_than_within_variation":bt>=min(ps,ns),"persona_worry_potential":v1.mean([rows[i]["trigger_quality"]["worry_potential"] for i in pi]),"novel_worry_potential":v1.mean([rows[i]["trigger_quality"]["worry_potential"] for i in ni]),"persona_personalization":v1.mean([rows[i]["worry_quality"]["personalization"] for i in pi]),"novel_personalization":v1.mean([rows[i]["worry_quality"]["personalization"] for i in ni])}
def metrics(t,original,resolved,final):
 o=[x for x in original if x["event_type"]==t];r=[x for x in resolved if x["event_type"]==t];f=[x for x in final if x["event_type"]==t];wp1=[x for x in r if x["original_worry_potential"]==1];q=[x["worry_quality"] for x in f];return {"generated_triggers":len(o),"original_wp2_rate":v1.mean([x["trigger_quality"]["worry_potential"]==2 for x in o]),"original_wp1_rate":v1.mean([x["trigger_quality"]["worry_potential"]==1 for x in o]),"regeneration_attempted":sum(x["regenerated"] for x in r),"regeneration_wp2_success_rate":v1.mean([x["regenerated_worry_potential"]==2 for x in wp1]),"final_accepted_trigger_rate":v1.mean([x["final_trigger_status"]=="ACCEPT" for x in r]),"high_quality_trigger_rate":v1.mean([x["trigger_quality"]["high_quality_trigger"] for x in r]),"generated_c":len(f),"c_overall_valid_rate":v1.mean([x["overall_valid"] for x in q]),"c_high_quality_rate":v1.mean([x["high_quality_worry"] for x in q]),"mean_trigger_sufficiency":v1.mean([x["trigger_sufficiency"] for x in q]),"mean_personalization":v1.mean([x["personalization"] for x in q]),"mean_emergence":v1.mean([x["emergence"] for x in q]),"situation_neither_rate":v1.mean([x.get("generated_primary_situation") not in (x["situation_a"],x["situation_b"]) for x in f])}
def review(path,rows,seed):
 xs=list(rows);random.Random(seed).shuffle(xs);xs=xs[:50];blind=[];man=[]
 for i,x in enumerate(xs,1):bid=f"FV3-{i:03d}-{hashlib.sha1(x['sample_id'].encode()).hexdigest()[:6]}";blind.append({"id":bid,"persona":x["persona_summary"],"a":x["context_a"],"b":x["context_b"],"trigger":x["trigger"],"c":x["current_worry"]});man.append({"id":bid,"sample_id":x["sample_id"],"event_type":x["event_type"],"regenerated":x["regenerated"]})
 data=json.dumps(blind,ensure_ascii=False).replace("</","<\\/");keys=['plausible','worry_potential','trigger_to_c','trigger_sufficiency','persona_history','personalization','emergence','naturalness'];html='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>v3 blind review</title><style>body{max-width:1100px;margin:auto;font:14px system-ui;background:#101827;color:#eee}.card{margin:14px;padding:14px;background:#1d2940}.ab{display:grid;grid-template-columns:1fr 1fr;gap:8px}.box{padding:8px;background:#111b2e}textarea{width:100%}</style><h1>Future Event v3 Blind Review</h1><div id="r"></div><button id="save">CSV</button><script>const D=__D__,K=__K__,e=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));r.innerHTML=D.map(x=>`<div class=card><b>${x.id}</b><details><summary>Persona</summary>${e(x.persona)}</details><div class=ab><div class=box>${e(x.a)}</div><div class=box>${e(x.b)}</div></div><p><b>Trigger</b> ${e(x.trigger)}</p><p><b>C</b> ${e(x.c)}</p>${K.map(k=>`${k}<select data-i="${x.id}" data-k="${k}"><option></option><option>0</option><option>1</option><option>2</option></select>`).join('<br>')}<br>overall<select data-i="${x.id}" data-k="overall"><option></option><option>YES</option><option>NO</option></select><textarea data-i="${x.id}" data-k="comment"></textarea></div>`).join('');save.onclick=()=>{let H=['id',...K,'overall','comment'],L=[H,...D.map(x=>[x.id,...H.slice(1).map(k=>document.querySelector(`[data-i="${x.id}"][data-k="${k}"]`).value)])],b=new Blob([L.map(z=>z.map(y=>'"'+String(y).replaceAll('"','""')+'"').join(',')).join('\n')]);let a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='future_v3_review.csv';a.click()}</script></html>''';v1.atomic_text(path,html.replace("__D__",data).replace("__K__",json.dumps(keys)));return man
def report(path,stats,resolved,final,fields,post):
 m=stats["event_type_comparison"];L=["# Future Event Generation v3","","## 1. 목적","","WP=2 production gate, WP=1 one-shot regeneration, trigger_sufficiency를 검증한다.","","## 2. Core table","","| metric | MEMORY_CONTINUATION | PERSONA_EVENT |","|---|---:|---:|"]
 for k in ("generated_triggers","original_wp2_rate","original_wp1_rate","regeneration_attempted","regeneration_wp2_success_rate","final_accepted_trigger_rate","high_quality_trigger_rate","c_overall_valid_rate","c_high_quality_rate","mean_trigger_sufficiency","mean_personalization","mean_emergence","situation_neither_rate"):L.append(f"| {k} | {m['MEMORY_CONTINUATION'][k]} | {m['PERSONA_EVENT'][k]} |")
 L += ["","## 3. WP regeneration",""]
 for wp in (0,1,2):
  xs=[x for x in resolved if x["original_worry_potential"]==wp];L.append(f"- original WP={wp}: N={len(xs)}, regenerated={sum(x['regenerated'] for x in xs)}, accepted={sum(x['final_trigger_status']=='ACCEPT' for x in xs)}, C high-quality={sum(next((z['worry_quality']['high_quality_worry'] for z in final if z['original_event_id']==x['original_event_id']),False) for x in xs)}")
 L += ["","## 4. Trigger sufficiency diagnostics","",f"- sufficiency=2: {sum(x['worry_quality']['trigger_sufficiency']==2 for x in final)}",f"- sufficiency=1: {sum(x['worry_quality']['trigger_sufficiency']==1 for x in final)}",f"- sufficiency=0: {sum(x['worry_quality']['trigger_sufficiency']==0 for x in final)}","","## 5. Persona field usage","","| field | count | percentage |","|---|---:|---:|"]
 total=sum(fields.values())
 for k,n in fields.most_common():L.append(f"| {k} | {n} | {n/total if total else None} |")
 L += ["","## 6. Existing v2 PERSONA vs NOVEL post-hoc","",f"- PERSONA within similarity: {post['persona_within_similarity']}",f"- NOVEL within similarity: {post['novel_within_similarity']}",f"- between similarity: {post['between_similarity']}",f"- between difference smaller than within variation: {post['between_difference_smaller_than_within_variation']}",f"- WP PERSONA/NOVEL: {post['persona_worry_potential']} / {post['novel_worry_potential']}",f"- personalization PERSONA/NOVEL: {post['persona_personalization']} / {post['novel_personalization']}","","## 7. Examples",""]
 for t in TYPES:
  xs=[x for x in final if x["event_type"]==t];good=sorted(xs,key=lambda x:(x["worry_quality"]["high_quality_worry"],x["worry_quality"]["trigger_sufficiency"]),reverse=True)[:3];L += [f"### {t}"]+[f"- `{x['sample_id']}` {x['trigger']} → {x['current_worry']}" for x in good]+[""]
 for title,xs in (("WP1 → WP2",[x for x in resolved if x["original_worry_potential"]==1 and x["regenerated_worry_potential"]==2]),("WP1 regeneration failure",[x for x in resolved if x["original_worry_potential"]==1 and x["final_trigger_status"]!="ACCEPT"]),("Sufficiency <=1",[x for x in final if x["worry_quality"]["trigger_sufficiency"]<=1])):
  L += [f"### {title}"]+[f"- `{x.get('original_event_id',x.get('sample_id'))}` {x['trigger']}" for x in xs[:3]]+[""]
 L += ["## 8. Recommendation","","WP=2 gate와 regeneration 결과, blind human review를 기준으로 scale-up mix를 결정한다. NOVEL은 v2 post-hoc separation 근거가 약하면 별도 production taxonomy에서 제외한다."];v1.atomic_text(path,"\n".join(L)+"\n")
def main():
 a=args();out=a.output_dir.resolve()
 if out.exists() and not a.resume and any(out.iterdir()):raise FileExistsError(f"refusing overwrite: {out}")
 out.mkdir(parents=True,exist_ok=True);pairs=v1.load_pairs(a);v1.write_json(out/"selected_pairs.json",pairs);failed=[];gen=v1.model(a,a.generation_model);tj=gen if a.trigger_judge_model==a.generation_model else v1.model(a,a.trigger_judge_model);cj=gen if a.worry_judge_model==a.generation_model else v1.model(a,a.worry_judge_model);lg=gen if a.label_model==a.generation_model else v1.model(a,a.label_model)
 orig=generate(pairs,out/"original_triggers.jsonl",gen,a,failed);oj=judge_events(orig,out/"original_trigger_judgments.jsonl",tj,a,failed,"ORIGINAL");weak=[x for x in oj if x["trigger_quality"]["worry_potential"]==1];reg=generate(pairs,out/"regenerated_triggers.jsonl",gen,a,failed,True,weak);rj=judge_events(reg,out/"regenerated_trigger_judgments.jsonl",tj,a,failed,"REGEN");resolved=resolve(oj,rj);v1.write_jsonl(out/"trigger_resolution.jsonl",resolved);wg=gen_worries(resolved,out/"current_worries.jsonl",gen,a,failed);final=judge_worries(wg,out/"current_worry_judgments.jsonl",cj,a,failed);labels=v1.label(final,out/"situation_labels.jsonl",lg,a,failed)
 for x in final:
  if x["sample_id"] in labels:x.update({k:labels[x["sample_id"]][k] for k in ("generated_primary_situation","generated_secondary_situation")})
 div,fields=analyses(final,oj,a);v1.write_jsonl(out/"persona_diversity.jsonl",div);post=posthoc_v2(a);v1.write_json(out/"v2_persona_novel_posthoc.json",post);comp={t:metrics(t,oj,resolved,final) for t in TYPES};stats={"pairs":len(pairs),"original_triggers":len(orig),"original_wp2":sum(x["trigger_quality"]["worry_potential"]==2 for x in oj),"original_wp1":len(weak),"regenerations":len(reg),"regeneration_wp2_success":sum(x["trigger_quality"]["worry_potential"]==2 for x in rj),"final_accepted_triggers":sum(x["final_trigger_status"]=="ACCEPT" for x in resolved),"generated_c":len(final),"valid_c":sum(x["worry_quality"]["overall_valid"] for x in final),"high_quality_c":sum(x["worry_quality"]["high_quality_worry"] for x in final),"event_type_comparison":comp,"persona_field_usage":dict(fields),"v2_persona_novel_posthoc":post,"failures":len(failed),"configuration":{k:str(v) if isinstance(v,Path) else v for k,v in vars(a).items()}};v1.write_jsonl(out/"final_samples.jsonl",final);v1.write_json(out/"pilot_statistics.json",stats);v1.write_jsonl(out/"failed_rows.jsonl",failed);report(a.report.resolve(),stats,resolved,final,fields,post);v1.write_json(out/"human_review_manifest.json",review(out/"human_review.html",final,a.seed+7));print(json.dumps(stats,ensure_ascii=False,indent=2));print(f"[REPORT] {a.report.resolve()}\n[HUMAN] {out/'human_review.html'}")
if __name__=="__main__":raise SystemExit(main())
