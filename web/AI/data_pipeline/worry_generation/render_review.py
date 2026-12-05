#!/usr/bin/env python3
"""Render target labels, extracted labels, and worries in one review page."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
DEFAULT_RUN_DIR = (
    AI_ROOT
    / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407"
)
DEFAULT_GENERATION_DIR = (
    AI_ROOT
    / "data/generated/worries/persona_situation_panel/persona1000_situation13_s3407"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render input target vs blind extracted labels as standalone HTML."
    )
    parser.add_argument('--run-dir', type=Path, default=DEFAULT_RUN_DIR)
    parser.add_argument('--generation-dir', type=Path, default=DEFAULT_GENERATION_DIR)
    parser.add_argument('--output', type=Path)
    return parser.parse_args()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding='utf-8') as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {error}") from error
            if not isinstance(value, dict):
                raise ValueError(f"Expected object at {path}:{line_number}")
            rows.append(value)
    return rows


def compact_final(row: dict[str, Any]) -> dict[str, Any]:
    target = row.get("target_situation")
    primary = row.get("predicted_situation_primary")
    secondary = row.get("predicted_situation_secondary")
    return {
        "sample_id": row.get("sample_id"),
        "persona_id": row.get("persona_id"),
        'candidate_index': row.get('candidate_index'),
        'target': target,
        'primary': primary,
        "secondary": secondary,
        'match_type': "PRIMARY" if primary == target else "SECONDARY",
        'worry': row.get('worry'),
        "summary": row.get("summary"),
        'emotion_primary': row.get('emotion_primary'),
        "emotion_secondary": row.get("emotion_secondary"),
        "status": "ACCEPTED",
    }


def compact_rejected(attempt: dict[str, Any]) -> dict[str, Any]:
    predicted = attempt.get("predicted_situation")
    predicted = predicted if isinstance(predicted, dict) else {}
    return {
        "sample_id": attempt.get("sample_id"),
        "persona_id": attempt.get("persona_id"),
        'candidate_index': attempt.get('candidate_index'),
        'target': attempt.get("target_situation"),
        'primary': predicted.get('primary'),
        "secondary": predicted.get("secondary"),
        'match_type': "NONE",
        'worry': attempt.get('worry'),
        "summary": None,
        'emotion_primary': None,
        "emotion_secondary": None,
        "status": "LABEL_MISMATCH",
    }


def _sort_key(row: dict[str, Any]) -> tuple[str, str, str, int]:
    return (
        str(row.get('target')),
        str(row.get('primary')),
        str(row.get("sample_id")),
        int(row.get('candidate_index') or 0),
    )


def build_payload(
    final_rows: list[dict[str, Any]], attempts: list[dict[str, Any]]
) -> dict[str, Any]:
    accepted = [compact_final(row) for row in final_rows]
    strict = [row for row in accepted if row['match_type'] == "PRIMARY"]
    excluded = [row for row in accepted if row['match_type'] == "SECONDARY"]
    rejected = [
        compact_rejected(row)
        for row in attempts
        if row.get("status") == "LABEL_MISMATCH"
    ]
    for rows in (strict, excluded, rejected, accepted):
        rows.sort(key=_sort_key)
    return {
        "datasets": {
            "strict": strict,
            "excluded": excluded,
            "rejected": rejected,
            "accepted": accepted,
        },
        "statistics": {
            "strict_count": len(strict),
            'excluded_count': len(excluded),
            'rejected_count': len(rejected),
            'accepted_count': len(accepted),
        },
    }


def render_html(payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ':')).replace('</', '<\\/')
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Situation extraction review</title>
<style>
:root{{--bg:#f5f7f5;--surface:#fff;--ink:#18201b;--muted:#657168;--line:#d7ddd8;--green:#176b50;--green-bg:#e4f1eb;--amber:#8b5714;--amber-bg:#fff0d6;--red:#9d3939;--red-bg:#fbe8e8;--blue:#285d86;--blue-bg:#e6f0f7}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:0}}button,input,select{{font:inherit}}button{{cursor:pointer}}
header{{background:var(--surface);border-bottom:1px solid var(--line);padding:17px 24px}}.head{{max-width:1500px;margin:auto;display:flex;justify-content:space-between;align-items:flex-end;gap:20px;flex-wrap:wrap}}h1{{font-size:21px;line-height:1.3;font-weight:500;margin:0}}.sub{{color:var(--muted);margin-top:3px}}
.metrics{{display:flex;gap:22px;flex-wrap:wrap}}.metric span{{display:block;font-size:12px;color:var(--muted)}}.metric strong{{font-size:18px;font-weight:500;font-variant-numeric:tabular-nums}}
.filters{{max-width:1500px;margin:auto;padding:13px 24px;display:grid;grid-template-columns:minmax(210px,1fr) repeat(4,minmax(140px,210px));gap:10px;align-items:end}}label span{{display:block;color:var(--muted);font-size:12px;margin-bottom:4px}}input,select{{width:100%;height:38px;border:1px solid var(--line);border-radius:5px;background:var(--surface);color:var(--ink);padding:7px 9px}}
main{{max-width:1500px;margin:auto;padding:0 24px 26px;display:grid;grid-template-columns:minmax(340px,430px) minmax(0,1fr);gap:18px}}.list-pane,.detail{{background:var(--surface);border:1px solid var(--line);border-radius:6px;min-width:0}}.list-head{{display:flex;justify-content:space-between;padding:10px 13px;border-bottom:1px solid var(--line);color:var(--muted)}}.case-list{{max-height:calc(100vh - 226px);overflow:auto}}
.case-row{{display:block;width:100%;border:0;border-bottom:1px solid var(--line);background:transparent;color:var(--ink);padding:11px 13px;text-align:left}}.case-row:hover{{background:#f1f5f2}}.case-row.active{{background:var(--green-bg);box-shadow:inset 3px 0 var(--green)}}.labels{{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:5px}}.tag{{display:inline-block;padding:2px 6px;border-radius:4px;font-size:12px;white-space:nowrap}}.input-tag{{background:var(--amber-bg);color:var(--amber)}}.primary-tag{{background:var(--red-bg);color:var(--red)}}.secondary-tag{{background:var(--blue-bg);color:var(--blue)}}.arrow{{color:var(--muted)}}.snippet{{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;color:#354139}}.row-id{{margin-top:5px;color:var(--muted);font:11px ui-monospace,SFMono-Regular,Consolas,monospace}}
.detail{{padding:21px;align-self:start;position:sticky;top:12px;max-height:calc(100vh - 24px);overflow:auto}}.detail-top{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding-bottom:14px;border-bottom:1px solid var(--line)}}.state{{font-weight:500}}.state.none{{color:var(--red)}}.state.secondary{{color:var(--blue)}}.state.primary{{color:var(--green)}}.nav{{display:flex;gap:6px}}.nav button{{width:38px;height:38px;border:1px solid var(--line);border-radius:5px;background:var(--surface);color:var(--ink);font-size:20px}}.nav button:disabled{{opacity:.35;cursor:default}}
.compare{{display:grid;grid-template-columns:repeat(3,minmax(130px,1fr));gap:10px;margin:18px 0}}.label-box{{padding:12px;border-left:3px solid var(--line);background:#f4f6f4}}.label-box.input{{border-color:var(--amber)}}.label-box.primary{{border-color:var(--red)}}.label-box.secondary{{border-color:var(--blue)}}.label-box span{{display:block;color:var(--muted);font-size:12px}}.label-box strong{{display:block;margin-top:2px;font-size:16px;font-weight:500;overflow-wrap:anywhere}}
.worry-title{{color:var(--muted);font-size:12px;margin-top:4px}}.worry{{font-size:18px;line-height:1.72;margin:5px 0 22px;white-space:pre-wrap;overflow-wrap:anywhere}}.section{{border-top:1px solid var(--line);padding-top:15px;margin-top:15px}}h2{{font-size:14px;font-weight:500;margin:0 0 9px}}.extracted{{display:grid;grid-template-columns:repeat(2,minmax(150px,1fr));gap:10px}}.fact{{border-left:2px solid var(--line);padding-left:9px}}.fact span{{display:block;color:var(--muted);font-size:12px}}.fact strong{{font-weight:500}}.text{{white-space:pre-wrap;overflow-wrap:anywhere}}.meta{{font:12px ui-monospace,SFMono-Regular,Consolas,monospace;color:var(--muted);overflow-wrap:anywhere;margin-top:17px}}.empty{{padding:44px 18px;text-align:center;color:var(--muted)}}
@media(max-width:920px){{.filters{{grid-template-columns:1fr 1fr}}main{{grid-template-columns:1fr}}.case-list{{max-height:420px}}.detail{{position:static;max-height:none}}}}@media(max-width:560px){{header{{padding:15px}}.filters,main{{padding-left:15px;padding-right:15px}}.filters{{grid-template-columns:1fr}}.compare{{grid-template-columns:1fr}}.extracted{{grid-template-columns:1fr}}.worry{{font-size:16px}}}}
</style>
</head>
<body>
<header><div class="head"><div><h1>Situation extraction review</h1><div class="sub">입력 target과 blind 추출 결과를 Worry 원문과 함께 비교</div></div><div class="metrics"><div class="metric"><span>현재 데이터</span><strong id="datasetCount"></strong></div><div class="metric"><span>현재 필터</span><strong id="filteredCount"></strong></div><div class="metric"><span>선택 위치</span><strong id="position"></strong></div></div></div></header>
<section class="filters" aria-label="사례 필터"><label><span>검토 범위</span><select id="dataset"><option value="strict">최종 필터 통과</option><option value="excluded">최종 필터 제외</option><option value="rejected">라벨 게이트 탈락</option><option value="accepted">필터 전 채택 전체</option></select></label><label><span>검색</span><input id="search" type="search" placeholder="Worry 또는 ID"></label><label><span>입력 target</span><select id="target"></select></label><label><span>추출 primary</span><select id="primary"></select></label><label><span>입력 → Primary</span><select id="pair"></select></label></section>
<main><section class="list-pane"><div class="list-head"><span id="listTitle"></span><span id="listCount"></span></div><div id="caseList" class="case-list"></div></section><article id="detail" class="detail" aria-live="polite"></article></main>
<script>
const DATA={data};
const $=s=>document.querySelector(s),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
const names={{strict:'최종 필터 통과',excluded:'최종 필터 제외 (Secondary-only)',rejected:'라벨 게이트 탈락',accepted:'필터 전 채택 전체'}},state={{base:[],rows:[],index:0}};
const option=(v,t=v)=>`<option value="${{esc(v)}}">${{esc(t)}}</option>`;
function rebuildOptions(){{const labels=[...new Set(state.base.flatMap(x=>[x.target,x.primary]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ko'));$('#target').innerHTML=option('','전체')+labels.map(x=>option(x)).join('');$('#primary').innerHTML=option('','전체')+labels.map(x=>option(x)).join('');const counts=new Map;state.base.forEach(x=>{{const k=`${{x.target}}|||${{x.primary}}`;counts.set(k,(counts.get(k)||0)+1)}});const pairs=[...counts].sort((a,b)=>b[1]-a[1]);$('#pair').innerHTML=option('','전체')+pairs.map(([k,n])=>{{const [t,p]=k.split('|||');return option(k,`${{t}} → ${{p}} (${{n.toLocaleString()}})`)}}).join('')}}
function changeDataset(){{state.base=DATA.datasets[$('#dataset').value];state.index=0;$('#search').value='';rebuildOptions();applyFilters()}}
function applyFilters(){{const q=$('#search').value.trim().toLocaleLowerCase('ko'),t=$('#target').value,p=$('#primary').value,pair=$('#pair').value;state.rows=state.base.filter(x=>{{const hay=[x.worry,x.sample_id,x.persona_id].join(' ').toLocaleLowerCase('ko');return(!q||hay.includes(q))&&(!t||x.target===t)&&(!p||x.primary===p)&&(!pair||`${{x.target}}|||${{x.primary}}`===pair)}});state.index=0;render()}}
function renderList(){{const box=$('#caseList');if(!state.rows.length){{box.innerHTML='<div class="empty">일치하는 사례가 없습니다.</div>';return}}const start=Math.max(0,state.index-25),end=Math.min(state.rows.length,start+60);box.innerHTML=state.rows.slice(start,end).map((x,i)=>{{const idx=start+i;return `<button type="button" class="case-row ${{idx===state.index?'active':''}}" data-index="${{idx}}"><span class="labels"><span class="tag input-tag">입력 ${{esc(x.target)}}</span><span class="arrow">→</span><span class="tag primary-tag">P ${{esc(x.primary)}}</span><span class="tag secondary-tag">S ${{esc(x.secondary??'없음')}}</span></span><span class="snippet">${{esc(x.worry)}}</span><span class="row-id">${{esc(x.sample_id)}} · candidate ${{esc(x.candidate_index)}}</span></button>`}}).join('');box.querySelectorAll('[data-index]').forEach(b=>b.onclick=()=>{{state.index=Number(b.dataset.index);render()}});box.querySelector('.active')?.scrollIntoView({{block:'nearest'}})}}
const fact=(label,value)=>`<div class="fact"><span>${{label}}</span><strong>${{esc(value??'저장되지 않음')}}</strong></div>`;
function renderDetail(){{const d=$('#detail');if(!state.rows.length){{d.innerHTML='<div class="empty">필터를 변경해 사례를 선택하세요.</div>';return}}const x=state.rows[state.index],status=x.match_type==='NONE'?['none','Target이 추출 라벨에 없음']:x.match_type==='SECONDARY'?['secondary','Target이 Secondary로 추출됨']:['primary','Target이 Primary로 추출됨'];d.innerHTML=`<div class="detail-top"><div class="state ${{status[0]}}">${{status[1]}}</div><div class="nav"><button type="button" id="prev" aria-label="이전 사례" ${{state.index===0?'disabled':''}}>‹</button><button type="button" id="next" aria-label="다음 사례" ${{state.index===state.rows.length-1?'disabled':''}}>›</button></div></div><div class="compare"><div class="label-box input"><span>입력된 target</span><strong>${{esc(x.target)}}</strong></div><div class="label-box primary"><span>추출된 Primary</span><strong>${{esc(x.primary??'없음')}}</strong></div><div class="label-box secondary"><span>추출된 Secondary</span><strong>${{esc(x.secondary??'없음')}}</strong></div></div><div class="worry-title">Worry</div><div class="worry">${{esc(x.worry)}}</div><section class="section"><h2>추출 결과</h2><div class="extracted">${{fact('Emotion Primary',x.emotion_primary)}}${{fact('Emotion Secondary',x.emotion_secondary)}}${{fact('Situation Primary',x.primary)}}${{fact('Situation Secondary',x.secondary)}}</div></section>${{x.summary?`<section class="section"><h2>추출 Summary</h2><div class="text">${{esc(x.summary)}}</div></section>`:''}}<div class="meta">${{esc(x.status)}} · ${{esc(x.sample_id)}} · persona ${{esc(x.persona_id)}} · candidate ${{esc(x.candidate_index)}}</div>`;$('#prev').onclick=()=>{{if(state.index>0){{state.index--;render()}}}};$('#next').onclick=()=>{{if(state.index<state.rows.length-1){{state.index++;render()}}}}}}
function render(){{const name=names[$('#dataset').value];$('#datasetCount').textContent=state.base.length.toLocaleString();$('#filteredCount').textContent=state.rows.length.toLocaleString();$('#position').textContent=state.rows.length?`${{state.index+1}} / ${{state.rows.length.toLocaleString()}}`:'0';$('#listTitle').textContent=name;$('#listCount').textContent=state.rows.length.toLocaleString();renderList();renderDetail()}}
$('#dataset').addEventListener('change',changeDataset);['search','target','primary','pair'].forEach(id=>$('#'+id).addEventListener(id==='search'?'input':'change',applyFilters));document.addEventListener('keydown',e=>{{if(e.target.matches('input,select'))return;if(e.key==='ArrowLeft'&&state.index>0){{state.index--;render()}}if(e.key==='ArrowRight'&&state.index<state.rows.length-1){{state.index++;render()}}}});changeDataset();
</script>
</body>
</html>
"""


def write_review(
    run_dir: Path,
    output: Path | None = None,
    generation_dir: Path | None = None,
) -> tuple[Path, dict[str, Any]]:
    run_dir = run_dir.resolve()
    output = (output or run_dir / 'worry_generation_review.html').resolve()
    final_rows = read_jsonl(run_dir / "all_results.jsonl")
    attempts_dir = (generation_dir or run_dir).resolve()
    attempts = read_jsonl(attempts_dir / "candidate_attempts.jsonl")
    payload = build_payload(final_rows, attempts)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(payload), encoding='utf-8')
    return output, payload["statistics"]


def main() -> int:
    args = parse_args()
    output, stats = write_review(
        args.run_dir, args.output, generation_dir=args.generation_dir
    )
    print(
        f"[DONE] strict={stats['strict_count']} excluded={stats['excluded_count']} "
        f"rejected={stats['rejected_count']} accepted={stats['accepted_count']} "
        f"output={output}",
        flush=True,
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
