"""Build a standalone review page from completed quote-worry Judge results."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


RESULTS_ROOT = Path(__file__).resolve().parents[1] / "data/retrieved/quote_worry_candidates"
DEFAULT_RUN_DIR = RESULTS_ROOT / "judged_top10"


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    rows.sort(key=lambda row: (int(row["quote_id"]), int(row["rank"])))
    return rows


def review_record(row: dict) -> dict:
    judgment = row.get("judgment")
    if judgment is None:
        status = "failed"
        reason = "; ".join(row.get("validation", {}).get("errors") or [])
        risk_flags = []
        response = None
    else:
        status = "approved" if judgment["appropriate"] else "rejected"
        reason = judgment["reason"]
        risk_flags = judgment.get("risk_flags") or []
        response = judgment.get("response")
    return {
        "quote_id": str(row["quote_id"]),
        "quote": row["quote"],
        "rank": row["rank"],
        "score": row.get("final_score"),
        "worry": row["worry"],
        "status": status,
        "reason": reason,
        "risk_flags": risk_flags,
        "response": response,
    }


PAGE = r'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>명언-걱정 매칭 검토</title>
<style>
:root{color-scheme:light;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:0;color:#202729;background:#f4f6f6}
*{box-sizing:border-box}
body{margin:0;font-size:14px;line-height:1.55}
header{border-bottom:1px solid #d9e0df;background:#fff}
.wrap{max-width:1600px;margin:auto;padding:20px 24px}
h1{font-size:22px;line-height:1.25;margin:0 0 4px;font-weight:700}
.meta{color:#59676a;margin:0}
.counts{display:flex;gap:22px;flex-wrap:wrap;margin-top:16px}
.counts span{color:#59676a}.counts strong{color:#202729;font-size:19px;margin-right:5px}
.counts .yes strong{color:#147457}.counts .no strong{color:#b3453c}.counts .failed-count strong{color:#855b23}
.toolbar{display:grid;grid-template-columns:minmax(220px,2fr) minmax(220px,1.5fr) repeat(2,minmax(130px,1fr));gap:10px;align-items:end;padding-top:18px;padding-bottom:16px}
.field{display:flex;flex-direction:column;gap:4px;font-size:12px;color:#526165;font-weight:600}
input,select,button{font:inherit;letter-spacing:0}
input,select{width:100%;height:38px;padding:7px 10px;border:1px solid #c7d2d1;border-radius:4px;background:#fff;color:#202729}
input:focus,select:focus,button:focus-visible{outline:2px solid #16836e;outline-offset:1px}
.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 0 10px;color:#58676a}
.table-wrap{overflow-x:auto;background:#fff;border:1px solid #d9e0df;border-radius:5px}
table{border-collapse:collapse;width:100%;table-layout:fixed}
th{text-align:left;padding:10px 12px;background:#edf2f1;color:#3f5052;font-size:12px;position:sticky;top:0;z-index:1}
td{vertical-align:top;padding:13px 12px;border-top:1px solid #e3e8e7;white-space:pre-wrap;overflow-wrap:anywhere}
th:nth-child(1){width:18%}th:nth-child(2){width:6%}th:nth-child(3){width:25%}th:nth-child(4){width:26%}th:nth-child(5){width:25%}
.quote-id,.score{display:block;color:#687779;font-size:12px;margin-bottom:5px}
.quote{font-weight:600}.worry{color:#24383b}.reason{margin-top:7px}.response{color:#21413b}
.badge{display:inline-block;border-radius:3px;padding:2px 6px;font-size:12px;font-weight:700}
.approved{background:#e1f3ea;color:#176849}.rejected{background:#fae8e6;color:#a43d34}.failed{background:#f8edd8;color:#805718}
.flags{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}.flag{font-size:11px;color:#8d4239;background:#fff1ef;padding:2px 5px;border-radius:3px}
.empty{text-align:center;padding:50px 16px;color:#687779}
.pager{display:flex;align-items:center;justify-content:flex-end;gap:10px;padding:14px 0 30px}
button{border:1px solid #c7d2d1;border-radius:4px;background:#fff;padding:6px 12px;cursor:pointer;color:#263538}
button:disabled{opacity:.45;cursor:default}
@media(max-width:900px){.toolbar{grid-template-columns:1fr 1fr}.wrap{padding:16px}table{min-width:980px}}
@media(max-width:540px){.toolbar{grid-template-columns:1fr}.counts{gap:10px 18px}.counts strong{font-size:17px}}
</style>
</head>
<body>
<header><div class="wrap">
<h1>명언-걱정 매칭 검토</h1>
<p class="meta"><span id="run-name"></span> · <span id="model"></span></p>
<div class="counts"><span><strong id="total"></strong>검토 대상</span><span class="yes"><strong id="approved"></strong>적절</span><span class="no"><strong id="rejected"></strong>부적절</span><span class="failed-count"><strong id="failed"></strong>검증 실패</span><span><strong id="quotes"></strong>명언</span></div>
</div></header>
<main class="wrap">
<div class="toolbar">
<label class="field">본문 검색<input id="search" type="search" placeholder="명언, 걱정, 판단 근거, 위로"></label>
<label class="field">명언<select id="quote-filter"><option value="">전체 명언</option></select></label>
<label class="field">판단<select id="status-filter"><option value="">전체</option><option value="approved">적절</option><option value="rejected">부적절</option><option value="failed">검증 실패</option></select></label>
<label class="field">위험 플래그<select id="risk-filter"><option value="">전체</option></select></label>
</div>
<div class="bar"><span id="shown"></span><span>명언별 후보 순위순</span></div>
<div class="table-wrap"><table><thead><tr><th>명언</th><th>순위</th><th>걱정</th><th>판단</th><th>생성 위로</th></tr></thead><tbody id="results"></tbody></table><div class="empty" id="empty" hidden>해당하는 매칭이 없습니다.</div></div>
<div class="pager"><button id="prev" type="button">이전</button><span id="page"></span><button id="next" type="button">다음</button></div>
</main>
<script id="review-data" type="application/json">__REVIEW_DATA__</script>
<script>
const payload=JSON.parse(document.querySelector('#review-data').textContent);
const rows=payload.rows;
const $=id=>document.getElementById(id);
const pageSize=50;
let page=0;
const number=new Intl.NumberFormat('ko-KR');
function option(select,value,label){const node=document.createElement('option');node.value=value;node.textContent=label;select.append(node)}
function addText(parent,tag,value,className){const node=document.createElement(tag);node.textContent=value??'';if(className)node.className=className;parent.append(node);return node}
function countStatus(value){return rows.filter(row=>row.status===value).length}
const quoteMap=new Map();
const flags=new Set();
for(const row of rows){if(!quoteMap.has(row.quote_id))quoteMap.set(row.quote_id,row.quote);for(const flag of row.risk_flags)flags.add(flag)}
for(const [id,quote] of quoteMap)option($('quote-filter'),id,`#${id} · ${quote.slice(0,55)}`);
for(const flag of [...flags].sort())option($('risk-filter'),flag,flag);
$('model').textContent=payload.model;
$('run-name').textContent=payload.run_name;
$('total').textContent=number.format(rows.length);
$('approved').textContent=number.format(countStatus('approved'));
$('rejected').textContent=number.format(countStatus('rejected'));
$('failed').textContent=number.format(countStatus('failed'));
$('quotes').textContent=number.format(quoteMap.size);
function filteredRows(){
  const query=$('search').value.trim().toLocaleLowerCase();
  const quote=$('quote-filter').value,status=$('status-filter').value,risk=$('risk-filter').value;
  return rows.filter(row=>(!quote||row.quote_id===quote)&&(!status||row.status===status)&&(!risk||row.risk_flags.includes(risk))&&(!query||[row.quote,row.worry,row.reason,row.response||''].some(value=>value.toLocaleLowerCase().includes(query))));
}
function render(){
  const matches=filteredRows();
  const pages=Math.max(1,Math.ceil(matches.length/pageSize));
  page=Math.min(page,pages-1);
  const start=page*pageSize;
  const body=$('results');body.replaceChildren();
  const fragment=document.createDocumentFragment();
  for(const row of matches.slice(start,start+pageSize)){
    const tr=document.createElement('tr');
    const quote=document.createElement('td');addText(quote,'span',`#${row.quote_id}`,'quote-id');addText(quote,'span',row.quote,'quote');tr.append(quote);
    const rank=document.createElement('td');addText(rank,'strong',String(row.rank));if(row.score!==null)addText(rank,'span',row.score.toFixed(3),'score');tr.append(rank);
    const worry=document.createElement('td');addText(worry,'span',row.worry,'worry');tr.append(worry);
    const judgment=document.createElement('td');const labels={approved:'적절',rejected:'부적절',failed:'검증 실패'};addText(judgment,'span',labels[row.status],`badge ${row.status}`);addText(judgment,'div',row.reason,'reason');
    if(row.risk_flags.length){const list=addText(judgment,'div','','flags');for(const flag of row.risk_flags)addText(list,'span',flag,'flag')}
    tr.append(judgment);
    const response=document.createElement('td');addText(response,'span',row.response||'—','response');tr.append(response);
    fragment.append(tr);
  }
  body.append(fragment);
  $('empty').hidden=matches.length!==0;
  $('shown').textContent=`${number.format(matches.length)}건 중 ${matches.length?number.format(start+1):0}–${number.format(Math.min(start+pageSize,matches.length))}건 표시`;
  $('page').textContent=`${page+1} / ${pages}`;
  $('prev').disabled=page===0;$('next').disabled=page>=pages-1;
}
for(const id of ['search','quote-filter','status-filter','risk-filter'])$(id).addEventListener(id==='search'?'input':'change',()=>{page=0;render()});
$('prev').addEventListener('click',()=>{page--;render()});
$('next').addEventListener('click',()=>{page++;render()});
render();
</script>
</body></html>
'''


def render(run_dir: Path, output: Path | None = None) -> Path:
    source = run_dir / "all_judged_pairs.jsonl"
    rows = read_rows(source)
    failures = run_dir / "failures.jsonl"
    if failures.exists():
        rows.extend(read_rows(failures))
        rows.sort(key=lambda row: (int(row["quote_id"]), int(row["rank"])))
    config_path = run_dir / "run_config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    payload = {
        "model": config.get("contract", {}).get("judge_model", "Judge"),
        "run_name": run_dir.name,
        "rows": [review_record(row) for row in rows],
    }
    embedded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    embedded = embedded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    output = output or run_dir / "review.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(PAGE.replace("__REVIEW_DATA__", embedded), encoding="utf-8")
    return output


def render_all(root: Path) -> list[Path]:
    runs = sorted(
        path for path in root.iterdir()
        if path.is_dir() and (path / "all_judged_pairs.jsonl").is_file()
    )
    if not runs:
        raise FileNotFoundError(f"No Judge results found under {root}")
    return [render(run) for run in runs]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path, nargs="?", default=DEFAULT_RUN_DIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--all", action="store_true", help="Render every Judge run under run_dir")
    args = parser.parse_args()
    if args.all:
        if args.output:
            parser.error("--output cannot be combined with --all")
        root = args.run_dir if args.run_dir != DEFAULT_RUN_DIR else RESULTS_ROOT
        for path in render_all(root):
            print(path)
    else:
        print(render(args.run_dir, args.output))
