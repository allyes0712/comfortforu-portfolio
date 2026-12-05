#!/usr/bin/env python3
"""Generate-and-filter pilot for joint-dependent multi-context worries.

This runner deliberately does not alter the frozen Temporal judge outputs.  It
selects informative annotated pairs, generates K current worries for each pair,
judges the realized A/B/C samples, and summarizes pair-level realizability.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

HERE = Path(__file__).resolve().parent
PIPELINE_ROOT = HERE.parents[1]
AI_ROOT = PIPELINE_ROOT.parent
sys.path.insert(0, str(PIPELINE_ROOT))

from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator

DEFAULT_SOURCE = AI_ROOT / "data/experiments/nemotron_dual_axis_pilot_10"
DEFAULT_OUTPUT = AI_ROOT / "data/experiments/nemotron_composition_generation_pilot_15"
GENERATOR_SCHEMA = "context_generation_v1"
JUDGE_SCHEMA = "generated_c_quality_v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the revised Composition generate-and-filter pilot")
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--num-pairs", type=int, default=15)
    parser.add_argument("--candidates-per-pair", type=int, default=3)
    parser.add_argument("--temperature", type=float, default=0.9)
    parser.add_argument("--generation-model", default="gemma4:26b")
    parser.add_argument("--judge-model", default="gemma4:26b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--seed", type=int, default=3407)
    parser.add_argument("--annotation-samples", type=int, default=30)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--skip-generation", action="store_true", help="Rebuild reports from matching caches only")
    return parser.parse_args()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def write_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def prompt_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def load_annotations(source: Path) -> list[dict[str, Any]]:
    candidates = [
        source / "annotation_analysis/joined_pair_annotations.csv",
        source / "dual_axis_human_annotations.csv",
    ]
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None:
        raise FileNotFoundError("Human annotation CSV not found in source directory")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    completed = [row for row in rows if row.get("human_composition_score", "").strip() in {"0", "1", "2"}]
    if not completed:
        raise ValueError(f"No completed Composition annotations in {path}")
    return completed


def annotation_value(row: dict[str, Any], key: str, fallback: str = "") -> str:
    value = row.get(key)
    return value if value not in (None, "") else row.get(fallback, "")


def selection_stratum(human: int, old: int) -> str:
    if human == 2 and old == 0:
        return "H2_OLD0"
    if human == 2 and old == 1:
        return "H2_OLD1"
    if human <= 1 and old == 2:
        return "H01_OLD2"
    return "CALIBRATION_FILL"


def select_pairs(annotation_rows: list[dict[str, Any]], num_pairs: int, seed: int) -> list[dict[str, Any]]:
    if num_pairs < 1:
        raise ValueError("num-pairs must be positive")
    prepared = []
    for row in annotation_rows:
        human = int(row["human_composition_score"])
        old = int(annotation_value(row, "judge_composition_score", "composition_judge.composition_score"))
        prepared.append({
            "pair_id": row["pair_id"],
            "persona_id": row["persona_id"],
            "node_a": row["node_a"],
            "node_b": row["node_b"],
            "context_a": annotation_value(row, "composition_judge.worry_a", "temporal_judge.worry_a"),
            "context_b": annotation_value(row, "composition_judge.worry_b", "temporal_judge.worry_b"),
            "similarity": float(annotation_value(row, "similarity", "embedding_similarity")),
            "similarity_bin": row.get("similarity_bin", "UNKNOWN"),
            "human_composition_score": human,
            "old_composition_score": old,
            "temporal_score": int(annotation_value(row, "judge_temporal_score", "temporal_judge.temporal_score") or 0),
            "selection_stratum": selection_stratum(human, old),
        })
    rng = random.Random(seed)
    rng.shuffle(prepared)
    priority = ("H2_OLD0", "H2_OLD1", "H01_OLD2", "CALIBRATION_FILL")
    selected: list[dict[str, Any]] = []
    used: set[str] = set()
    # Round-robin over evidence strata and similarity bins prevents one easy
    # category or one similarity range from dominating the small pilot.
    bins = ("LOW", "MID_LOW", "MID", "MID_HIGH", "HIGH", "UNKNOWN")
    while len(selected) < min(num_pairs, len(prepared)):
        changed = False
        for stratum in priority:
            for similarity_bin in bins:
                match = next((row for row in prepared if row["pair_id"] not in used and row["selection_stratum"] == stratum and row["similarity_bin"] == similarity_bin), None)
                if match:
                    selected.append(match)
                    used.add(match["pair_id"])
                    changed = True
                    if len(selected) == num_pairs:
                        break
            if len(selected) == num_pairs:
                break
        if not changed:
            break
    return selected


def fill_prompt(path: Path, replacements: dict[str, str]) -> str:
    text = path.read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace("{" + key + "}", value)
    return text


def parse_generation(raw: str) -> dict[str, Any]:
    value = extract_json_object(raw)
    trigger = value.get("trigger")
    current = value.get("current_worry")
    trace = value.get("generation_trace")
    if not isinstance(trigger, str) or not trigger.strip():
        raise ValueError("trigger must be a non-empty string")
    if not isinstance(current, str) or not current.strip():
        raise ValueError("current_worry must be a non-empty string")
    if not isinstance(trace, dict):
        raise ValueError("generation_trace must be an object")
    for key in ("context_a_contribution", "context_b_contribution", "interaction"):
        if not isinstance(trace.get(key), str) or not trace[key].strip():
            raise ValueError(f"generation_trace.{key} must be a non-empty string")
    if not isinstance(trace.get("expected_joint_dependency"), bool):
        raise ValueError("generation_trace.expected_joint_dependency must be boolean")
    return {"trigger": trigger.strip(), "current_worry": current.strip(), "generation_trace": trace}


def parse_quality(raw: str) -> dict[str, Any]:
    value = extract_json_object(raw)
    dimensions = ("context_a_utilization", "context_b_utilization", "joint_dependency", "emergence", "trigger_plausibility", "naturalness")
    for key in dimensions:
        if value.get(key) not in (0, 1, 2):
            raise ValueError(f"{key} must be 0, 1, or 2")
    flags = ("recap_failure", "unsupported_major_fact", "unsupported_causality", "overall_usable", "strong_multi_context")
    for key in flags:
        if not isinstance(value.get(key), bool):
            raise ValueError(f"{key} must be boolean")
    ablation = value.get("ablation")
    if not isinstance(ablation, dict) or any(not isinstance(ablation.get(key), bool) for key in ("a_only_sufficient", "b_only_sufficient", "both_needed")):
        raise ValueError("ablation must contain three boolean fields")
    reasons = value.get("failure_reasons")
    if not isinstance(reasons, list) or not all(isinstance(item, str) for item in reasons):
        raise ValueError("failure_reasons must be an array of strings")
    # Recompute the documented minimum gate so an inconsistent model boolean
    # cannot silently pass a sample.
    computed_usable = (
        value["context_a_utilization"] >= 1 and value["context_b_utilization"] >= 1
        and value["joint_dependency"] >= 1 and value["emergence"] >= 1
        and not value["recap_failure"] and not value["unsupported_major_fact"]
        and not value["unsupported_causality"] and value["trigger_plausibility"] >= 1
        and value["naturalness"] >= 1
    )
    computed_strong = computed_usable and all(value[key] == 2 for key in ("context_a_utilization", "context_b_utilization", "joint_dependency", "emergence"))
    return {**{key: value[key] for key in dimensions}, **{key: value[key] for key in flags}, "ablation": ablation, "failure_reasons": reasons, "reason": str(value.get("reason") or ""), "computed_usable": computed_usable, "computed_strong_multi_context": computed_strong}


def run_generation(pairs: list[dict[str, Any]], path: Path, generator: Any, count: int, temperature: float, seed: int, resume: bool, failures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prompt_path = HERE / "context_worry_generator.md"
    identity = f"{GENERATOR_SCHEMA}:{prompt_hash(prompt_path)}"
    existing = read_jsonl(path) if resume and path.exists() else []
    cache = {(row["pair_id"], row["candidate_index"]): row for row in existing if row.get("generator_identity") == identity}
    if not resume:
        write_jsonl(path, [])
    for pair_index, pair in enumerate(pairs):
        for candidate_index in range(1, count + 1):
            key = (pair["pair_id"], candidate_index)
            if key in cache:
                continue
            prompt = fill_prompt(prompt_path, {"context_a": pair["context_a"], "context_b": pair["context_b"]})
            try:
                raw = generator.generate(prompt, max_new_tokens=1024, temperature=temperature, seed=seed + pair_index * 100 + candidate_index)
                row = {**pair, "candidate_id": f"{pair['pair_id']}-c{candidate_index}", "candidate_index": candidate_index, **parse_generation(raw), "generator_identity": identity}
                append_jsonl(path, row)
                cache[key] = row
                print(f"[GENERATE {len(cache)}/{len(pairs)*count}] {row['candidate_id']}", flush=True)
            except Exception as error:
                failures.append({"stage": "GENERATION", "pair_id": pair["pair_id"], "candidate_index": candidate_index, "error": repr(error)})
                print(f"[FAILED GENERATION] {pair['pair_id']} c{candidate_index}: {error}", flush=True)
    return [cache[(pair["pair_id"], index)] for pair in pairs for index in range(1, count + 1) if (pair["pair_id"], index) in cache]


def run_judging(generated: list[dict[str, Any]], path: Path, generator: Any, seed: int, resume: bool, failures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prompt_path = HERE / "context_judge_prompt.md"
    identity = f"{JUDGE_SCHEMA}:{prompt_hash(prompt_path)}"
    existing = read_jsonl(path) if resume and path.exists() else []
    cache = {row["candidate_id"]: row for row in existing if row.get("judge_identity") == identity}
    if not resume:
        write_jsonl(path, [])
    for index, candidate in enumerate(generated, 1):
        if candidate["candidate_id"] in cache:
            continue
        prompt = fill_prompt(prompt_path, {"context_a": candidate["context_a"], "context_b": candidate["context_b"], "trigger": candidate["trigger"], "current_worry": candidate["current_worry"]})
        try:
            raw = generator.generate(prompt, max_new_tokens=768, temperature=0.0, seed=seed + 10000 + index)
            row = {**candidate, "quality": parse_quality(raw), "judge_identity": identity}
            append_jsonl(path, row)
            cache[candidate["candidate_id"]] = row
            print(f"[JUDGE {len(cache)}/{len(generated)}] {candidate['candidate_id']} usable={row['quality']['computed_usable']}", flush=True)
        except Exception as error:
            failures.append({"stage": "QUALITY_JUDGE", "candidate_id": candidate["candidate_id"], "error": repr(error)})
            print(f"[FAILED JUDGE] {candidate['candidate_id']}: {error}", flush=True)
    return [cache[row["candidate_id"]] for row in generated if row["candidate_id"] in cache]


def pair_results(pairs: list[dict[str, Any]], judged: list[dict[str, Any]], expected: int) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in judged:
        grouped[row["pair_id"]].append(row)
    results = []
    for pair in pairs:
        rows = grouped[pair["pair_id"]]
        valid = [row for row in rows if row["quality"]["computed_usable"]]
        strong = [row for row in rows if row["quality"]["computed_strong_multi_context"]]
        results.append({**pair, "expected_count": expected, "generated_count": len(rows), "valid_count": len(valid), "strong_count": len(strong), "realizable": bool(valid), "robustness": len(valid) / len(rows) if rows else 0.0, "best_candidate_id": max(rows, key=lambda row: (row["quality"]["joint_dependency"], row["quality"]["emergence"], row["quality"]["naturalness"]))["candidate_id"] if rows else None})
    return results


def make_statistics(pairs: list[dict[str, Any]], judged: list[dict[str, Any]], results: list[dict[str, Any]], args: argparse.Namespace) -> dict[str, Any]:
    quality = [row["quality"] for row in judged]
    usable = [row for row in judged if row["quality"]["computed_usable"]]
    return {
        "configuration": {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
        "selected_pairs": len(pairs), "generated_candidates": len(judged), "usable_candidates": len(usable),
        "usable_rate": len(usable) / len(judged) if judged else 0.0,
        "strong_candidates": sum(row["quality"]["computed_strong_multi_context"] for row in judged),
        "realizable_pairs": sum(row["realizable"] for row in results),
        "realizable_rate": sum(row["realizable"] for row in results) / len(results) if results else 0.0,
        "mean_robustness": sum(row["robustness"] for row in results) / len(results) if results else 0.0,
        "selection_strata": dict(Counter(row["selection_stratum"] for row in pairs)),
        "similarity_bins": dict(Counter(row["similarity_bin"] for row in pairs)),
        "realizability_by_old_score": {str(score): {"pairs": len(bucket), "realizable": sum(row["realizable"] for row in bucket), "rate": sum(row["realizable"] for row in bucket) / len(bucket) if bucket else None} for score in range(3) for bucket in [[row for row in results if row["old_composition_score"] == score]]},
        "quality_means": {key: sum(row[key] for row in quality) / len(quality) if quality else None for key in ("context_a_utilization", "context_b_utilization", "joint_dependency", "emergence", "trigger_plausibility", "naturalness")},
        "failure_reasons": dict(Counter(reason for row in quality for reason in row["failure_reasons"])),
        "flag_counts": {key: sum(row[key] for row in quality) for key in ("recap_failure", "unsupported_major_fact", "unsupported_causality")},
    }


def render_review(path: Path, pairs: list[dict[str, Any]], judged: list[dict[str, Any]], results: list[dict[str, Any]], statistics: dict[str, Any]) -> None:
    payload = json.dumps({"pairs": pairs, "candidates": judged, "results": results, "statistics": statistics}, ensure_ascii=False).replace("</", "<\\/")
    template = """<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\"><title>Composition Generation Pilot</title><style>
body{margin:0;background:#0b1020;color:#eef2ff;font:14px/1.55 system-ui}header{position:sticky;top:0;background:#0b1020ee;padding:15px 24px;border-bottom:1px solid #344262;z-index:2}main{max-width:1500px;margin:auto;padding:20px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.metric,.pair,.candidate{background:#151d32;border:1px solid #344262;border-radius:9px;padding:13px;margin:10px 0}.metric b{display:block;font-size:22px}.contexts{display:grid;grid-template-columns:1fr 1fr;gap:10px}.context{background:#0e1628;padding:12px;border-radius:7px}.candidate.pass{border-color:#43c59e}.candidate.fail{border-color:#df6b77}.badge{display:inline-block;background:#2a3858;border-radius:12px;padding:2px 8px;margin:2px}.trace{color:#aab6d3}.worry{font-size:16px}select{background:#151d32;color:white;border:1px solid #56698e;padding:7px}@media(max-width:700px){.contexts{grid-template-columns:1fr}}</style></head><body><header><b>Generate-and-filter Composition Pilot</b> <select id=\"pick\"></select></header><main><div id=\"summary\" class=\"grid\"></div><div id=\"content\"></div></main><script>
const D=__DATA__,e=x=>String(x??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c])),pick=document.querySelector('#pick');pick.innerHTML=D.pairs.map((p,i)=>`<option value=\"${e(p.pair_id)}\">${i+1}. ${e(p.selection_stratum)} · ${e(p.similarity_bin)}</option>`).join('');const s=D.statistics;document.querySelector('#summary').innerHTML=Object.entries({'Pairs':s.selected_pairs,'Candidates':s.generated_candidates,'Usable':s.usable_candidates,'Realizable pairs':s.realizable_pairs,'Usable rate':(s.usable_rate*100).toFixed(1)+'%','Mean robustness':(s.mean_robustness*100).toFixed(1)+'%'}).map(([k,v])=>`<div class=\"metric\"><small>${k}</small><b>${v}</b></div>`).join('');function render(){const p=D.pairs.find(x=>x.pair_id===pick.value),r=D.results.find(x=>x.pair_id===p.pair_id),cs=D.candidates.filter(x=>x.pair_id===p.pair_id);document.querySelector('#content').innerHTML=`<div class=\"pair\"><b>${e(p.pair_id)}</b> <span class=\"badge\">${e(p.selection_stratum)}</span><span class=\"badge\">human ${p.human_composition_score} / old ${p.old_composition_score}</span><span class=\"badge\">sim ${p.similarity.toFixed(3)} ${e(p.similarity_bin)}</span><span class=\"badge\">valid ${r.valid_count}/${r.generated_count}</span><div class=\"contexts\"><div class=\"context\"><b>Context A</b><p>${e(p.context_a)}</p></div><div class=\"context\"><b>Context B</b><p>${e(p.context_b)}</p></div></div></div>`+cs.map(c=>{const q=c.quality,pass=q.computed_usable;return `<div class=\"candidate ${pass?'pass':'fail'}\"><b>${e(c.candidate_id)}</b> <span class=\"badge\">${pass?'USABLE':'FAIL'}</span><span class=\"badge\">strong ${q.computed_strong_multi_context?'YES':'NO'}</span><p><b>Trigger</b> ${e(c.trigger)}</p><p class=\"worry\"><b>Current Worry C</b><br>${e(c.current_worry)}</p><p class=\"trace\"><b>A trace</b> ${e(c.generation_trace.context_a_contribution)}<br><b>B trace</b> ${e(c.generation_trace.context_b_contribution)}<br><b>Interaction</b> ${e(c.generation_trace.interaction)}</p><p>A ${q.context_a_utilization} · B ${q.context_b_utilization} · Joint ${q.joint_dependency} · Emergence ${q.emergence} · Trigger ${q.trigger_plausibility} · Natural ${q.naturalness}</p><p>recap ${q.recap_failure?'⚑':'—'} · major fact ${q.unsupported_major_fact?'⚑':'—'} · causality ${q.unsupported_causality?'⚑':'—'}</p><p>${e(q.reason)}</p></div>`}).join('')}pick.onchange=render;render();</script></body></html>"""
    atomic_text(path, template.replace("__DATA__", payload))


def render_annotation(path: Path, rows: list[dict[str, Any]], seed: int, limit: int) -> None:
    sample = list(rows)
    random.Random(seed).shuffle(sample)
    sample = sample[:min(limit, len(sample))]
    blinded = [{key: row[key] for key in ("candidate_id", "pair_id", "context_a", "context_b", "trigger", "current_worry")} for row in sample]
    data = json.dumps(blinded, ensure_ascii=False).replace("</", "<\\/")
    template = """<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\"><title>Generated C Annotation</title><style>body{max-width:1100px;margin:auto;background:#101625;color:#eef2ff;font:15px/1.5 system-ui;padding:20px}.card{background:#192238;border:1px solid #415174;border-radius:9px;padding:16px;margin:15px}.ab{display:grid;grid-template-columns:1fr 1fr;gap:10px}.ctx{background:#0e1525;padding:10px}select,button{padding:6px;margin:3px}textarea{width:100%;min-height:55px}@media(max-width:700px){.ab{grid-template-columns:1fr}}</style></head><body><h1>Generated C Human Annotation</h1><p>Judge 결과와 similarity는 숨겨져 있습니다.</p><div id=\"root\"></div><button id=\"csv\">CSV 내보내기</button><script>const D=__DATA__,esc=x=>String(x??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c])),dims=['a_utilization','b_utilization','joint_dependency','emergence','grounded_natural'];document.querySelector('#root').innerHTML=D.map((x,i)=>`<div class=\"card\"><b>${i+1}/${D.length}</b><div class=\"ab\"><div class=\"ctx\"><b>A</b><p>${esc(x.context_a)}</p></div><div class=\"ctx\"><b>B</b><p>${esc(x.context_b)}</p></div></div><p><b>Trigger</b> ${esc(x.trigger)}</p><p><b>Current C</b> ${esc(x.current_worry)}</p>${dims.map(d=>`${d} <select data-id=\"${x.candidate_id}\" data-k=\"${d}\"><option value=\"\"></option><option>0</option><option>1</option><option>2</option></select>`).join('<br>')}<br>overall usable <select data-id=\"${x.candidate_id}\" data-k=\"overall_usable\"><option value=\"\"></option><option>YES</option><option>NO</option></select><textarea data-id=\"${x.candidate_id}\" data-k=\"comment\" placeholder=\"comment\"></textarea></div>`).join('');document.querySelector('#csv').onclick=()=>{const head=['candidate_id',...dims,'overall_usable','comment'],lines=[head];for(const x of D){const vals=[x.candidate_id,...head.slice(1).map(k=>document.querySelector(`[data-id=\"${x.candidate_id}\"][data-k=\"${k}\"]`).value)];lines.push(vals)}const q=v=>'\"'+String(v).replaceAll('\"','\"\"')+'\"',blob=new Blob([lines.map(r=>r.map(q).join(',')).join('\\n')],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='generated_c_human_annotations.csv';a.click()};</script></body></html>"""
    atomic_text(path, template.replace("__DATA__", data))


def main() -> int:
    args = parse_args()
    source, output = args.source_dir.resolve(), args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    pairs = select_pairs(load_annotations(source), args.num_pairs, args.seed)
    write_json(output / "selected_pairs.json", pairs)
    failures: list[dict[str, Any]] = []
    generation_path, judgment_path = output / "generated_candidates.jsonl", output / "generated_c_judgments.jsonl"
    if args.skip_generation:
        generated = read_jsonl(generation_path) if generation_path.exists() else []
        judged = read_jsonl(judgment_path) if judgment_path.exists() else []
    else:
        generation_model = OllamaTextGenerator({"name_or_path": args.generation_model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})
        judge_model = generation_model if args.judge_model == args.generation_model else OllamaTextGenerator({"name_or_path": args.judge_model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})
        generated = run_generation(pairs, generation_path, generation_model, args.candidates_per_pair, args.temperature, args.seed, args.resume, failures)
        judged = run_judging(generated, judgment_path, judge_model, args.seed, args.resume, failures)
    selected_ids = {row["pair_id"] for row in pairs}
    judged = [row for row in judged if row["pair_id"] in selected_ids]
    results = pair_results(pairs, judged, args.candidates_per_pair)
    stats = make_statistics(pairs, judged, results, args)
    write_jsonl(output / "pair_realizability.jsonl", results)
    write_json(output / "pilot_statistics.json", stats)
    write_jsonl(output / "failed_rows.jsonl", failures)
    render_review(output / "composition_generation_review.html", pairs, judged, results, stats)
    render_annotation(output / "generated_c_annotation.html", judged, args.seed + 1, args.annotation_samples)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"[REVIEW] {output / 'composition_generation_review.html'}")
    print(f"[ANNOTATION] {output / 'generated_c_annotation.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
