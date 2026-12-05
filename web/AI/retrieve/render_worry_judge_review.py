"""Render a standalone, Worry-centered review page from pairwise Judge output."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def group_results(rows: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    seen_pairs: set[str] = set()
    for row in rows:
        sample_id = str(row["sample_id"])
        pair_id = str(row.get("pair_id") or f"{sample_id}:{row['quote_id']}")
        if pair_id in seen_pairs:
            raise ValueError(f"Duplicate Judge pair: {pair_id}")
        seen_pairs.add(pair_id)
        group = groups.setdefault(sample_id, {
            "sample_id": sample_id,
            "worry": row["worry"],
            "summary": row.get("summary") or "",
            "situation": (row.get("worry_labels") or {}).get("situation") or [],
            "candidates": [],
        })
        if group["worry"] != row["worry"]:
            raise ValueError(f"Worry text differs within sample_id {sample_id}")
        judgment = row.get("judgment")
        if not row.get("validation", {}).get("valid") or judgment is None:
            status = "failed"
            reason = "; ".join(row.get("validation", {}).get("errors") or [])
        else:
            status = "approved" if judgment["appropriate"] else "rejected"
            reason = judgment.get("reason") or ""
        source = row.get("quote_source_metadata") or {}
        group["candidates"].append({
            "quote_id": str(row["quote_id"]),
            "quote": row["quote"],
            "rank": int(row["rank"]),
            "score": row.get("final_score"),
            "status": status,
            "reason": reason,
            "response": judgment.get("response") if judgment else None,
            "risk_flags": judgment.get("risk_flags") or [] if judgment else [],
            "author": source.get("author") or "",
        })
    for group in groups.values():
        group["candidates"].sort(key=lambda item: (item["rank"], item["quote_id"]))
        group["approved_count"] = sum(
            item["status"] == "approved" for item in group["candidates"]
        )
    return sorted(groups.values(), key=lambda item: item["sample_id"])


PAGE = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>걱정별 명언 매칭 검토</title><style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:0;color:#233135;background:#f5f7f6}*{box-sizing:border-box}
body{margin:0;font-size:14px;line-height:1.5}button,input,select{font:inherit;letter-spacing:0}
header{background:#fff;border-bottom:1px solid #d7e0de}.wrap{max-width:1510px;margin:auto;padding:19px 24px}
h1{font-size:22px;line-height:1.25;margin:0 0 4px}h2{font-size:16px;margin:0}p{margin:0}.muted{color:#647478}
.metrics{display:flex;flex-wrap:wrap;gap:12px 28px;margin-top:15px}.metrics span{color:#5c6d70}.metrics strong{color:#243336;font-size:20px;margin-right:5px;font-variant-numeric:tabular-nums}
.metrics .good strong{color:#176b52}.metrics .empty strong{color:#ab5547}
.overview{border-bottom:1px solid #d7e0de;background:#fff}.overview .wrap{padding-top:15px;padding-bottom:18px}
.overview-title{font-size:12px;font-weight:700;color:#526569;margin-bottom:8px}
.histogram{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}.histogram button{border:1px solid #d6e0dd;border-radius:4px;background:#fff;text-align:left;padding:8px 10px;cursor:pointer;min-width:0}
.histogram button[aria-pressed=true]{border-color:#17765d;background:#eef8f4}.histogram .label{display:block;font-size:12px;color:#526569}.histogram strong{display:block;font-size:17px;line-height:1.3}
.track{display:block;height:5px;background:#e8eeec;margin-top:7px}.track i{display:block;height:100%;background:#23866b}
.workspace{display:grid;grid-template-columns:minmax(310px,35%) minmax(0,1fr);gap:0;min-height:560px}
.sidebar{border-right:1px solid #d7e0de;background:#fff}.sidebar-head{padding:16px 18px;border-bottom:1px solid #e0e8e5}
.filters{display:grid;grid-template-columns:1fr 130px;gap:8px;margin-top:11px}input,select{width:100%;height:36px;border:1px solid #c9d5d2;border-radius:4px;background:#fff;padding:6px 8px;color:#253539}
input:focus,select:focus,button:focus-visible{outline:2px solid #178369;outline-offset:1px}.list{max-height:calc(100vh - 330px);min-height:470px;overflow:auto}
.worry-item{display:block;width:100%;padding:12px 18px;border:0;border-bottom:1px solid #e5eae8;background:#fff;color:inherit;text-align:left;cursor:pointer}
.worry-item:hover{background:#f6faf8}.worry-item[aria-selected=true]{background:#eaf5f0;border-left:3px solid #18775c;padding-left:15px}
.item-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:4px}.id{color:#587174;font-size:12px;font-weight:700}
.count{font-size:12px;font-weight:700;color:#176b52;white-space:nowrap}.count.zero{color:#a65345}.excerpt{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;color:#2c3d40}
.detail{padding:21px 25px 60px;min-width:0}.detail-head{border-bottom:1px solid #d7e0de;padding-bottom:15px}.detail-id{font-size:12px;font-weight:700;color:#567075}
.detail-worry{font-size:17px;font-weight:600;line-height:1.5;margin:6px 0 9px;overflow-wrap:anywhere}.detail-summary{color:#5e7072;overflow-wrap:anywhere}
.detail-meta{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px;color:#5d6f72;font-size:12px}.detail-meta span{padding-right:10px;border-right:1px solid #d5dfdc}.detail-meta span:last-child{border:0}
.tabs{display:flex;gap:3px;border-bottom:1px solid #d7e0de;margin-top:15px}.tabs button{padding:10px 13px;border:0;border-bottom:2px solid transparent;background:none;color:#596e70;cursor:pointer}
.tabs button[aria-selected=true]{color:#176e54;border-bottom-color:#176e54;font-weight:700}.candidate{display:grid;grid-template-columns:64px minmax(0,1fr);gap:14px;padding:18px 0;border-bottom:1px solid #dfe7e4}
.rank{font-size:12px;color:#657879;font-variant-numeric:tabular-nums}.rank strong{display:block;font-size:16px;color:#344b4d}.quote{font-size:15px;font-weight:650;line-height:1.5;overflow-wrap:anywhere}
.byline{font-size:12px;color:#697a7d;margin-top:2px}.status{font-size:11px;font-weight:700;padding:2px 5px;border-radius:3px;margin-left:8px;vertical-align:middle}
.status.approved{color:#176a50;background:#e2f3e9}.status.rejected{color:#a2463a;background:#f9eae7}.status.failed{color:#8b662d;background:#f7efd9}
.reason{margin-top:9px;color:#586b6d}.response{margin-top:10px;padding-left:11px;border-left:2px solid #70ac91;color:#29433b;white-space:pre-wrap;overflow-wrap:anywhere}
.flags{color:#a45547;font-size:12px;margin-top:6px}.no-results{padding:38px 0;color:#68797b}.foot{font-size:12px;color:#627477;padding-top:15px}
@media(max-width:1000px){.histogram{grid-template-columns:repeat(3,minmax(0,1fr))}.workspace{grid-template-columns:minmax(270px,40%) minmax(0,1fr)}}
@media(max-width:700px){.wrap{padding:16px}.workspace{display:block}.sidebar{border-right:0;border-bottom:1px solid #d7e0de}.list{max-height:280px;min-height:0}.detail{padding:18px 16px 40px}.candidate{grid-template-columns:46px minmax(0,1fr);gap:8px}}
@media(max-width:540px){.histogram{grid-template-columns:repeat(2,minmax(0,1fr))}.filters{grid-template-columns:minmax(0,1fr)}.filters input,.filters select{min-width:0}.metrics{gap:7px 17px}}
</style></head><body>
<header><div class="wrap"><h1>걱정별 명언 매칭 검토</h1><p class="muted"><span id="run-name"></span> · <span id="model"></span></p>
<div class="metrics"><span><strong id="worry-total"></strong>걱정</span><span class="good"><strong id="approved-total"></strong>승인 연결</span><span class="empty"><strong id="zero-total"></strong>연결 없음</span><span><strong id="judged-total"></strong>판정 완료</span><span><strong id="failed-total"></strong>검증 실패</span></div></div></header>
<section class="overview"><div class="wrap"><div class="overview-title">걱정당 승인 명언 수</div><div class="histogram" id="histogram"></div></div></section>
<main class="wrap workspace"><aside class="sidebar"><div class="sidebar-head"><h2>걱정 <span id="shown-count"></span></h2><div class="filters"><input id="search" type="search" aria-label="걱정 검색" placeholder="걱정 검색"><select id="sort" aria-label="정렬"><option value="id">ID순</option><option value="few">승인 적은 순</option><option value="many">승인 많은 순</option></select></div></div><div class="list" id="worry-list"></div></aside>
<section class="detail" id="detail"><div class="detail-head"><div class="detail-id" id="detail-id"></div><p class="detail-worry" id="detail-worry"></p><p class="detail-summary" id="detail-summary"></p><div class="detail-meta" id="detail-meta"></div></div>
<div class="tabs" role="tablist" aria-label="판정 상태"><button id="tab-approved" type="button" role="tab" aria-selected="true">승인 명언</button><button id="tab-all" type="button" role="tab" aria-selected="false">전체 판정</button></div><div id="candidate-list"></div><p class="foot">Judge 판정은 이 실험의 결과이며 서비스 연결 확정 전 검토가 필요합니다.</p></section></main>
<script id="review-data" type="application/json">__DATA__</script><script>
const data=JSON.parse(document.querySelector('#review-data').textContent),groups=data.groups,$=id=>document.getElementById(id),fmt=new Intl.NumberFormat('ko-KR');
let selected=groups[0]?.sample_id||null,mode='approved',bin='all';
const bins=[['0',0,0],['1–4',1,4],['5–9',5,9],['10–19',10,19],['20–29',20,29],['30+',30,Infinity]];
const totals=groups.flatMap(group=>group.candidates);$('run-name').textContent=data.run_name;$('model').textContent=data.model;
$('worry-total').textContent=fmt.format(groups.length);$('approved-total').textContent=fmt.format(totals.filter(item=>item.status==='approved').length);
$('zero-total').textContent=fmt.format(groups.filter(group=>!group.approved_count).length);$('judged-total').textContent=fmt.format(totals.filter(item=>item.status!=='failed').length);$('failed-total').textContent=fmt.format(totals.filter(item=>item.status==='failed').length);
function node(tag,value,className){const element=document.createElement(tag);element.textContent=value??'';if(className)element.className=className;return element}
const maxBin=Math.max(1,...bins.map(([,lo,hi])=>groups.filter(group=>group.approved_count>=lo&&group.approved_count<=hi).length));
for(const [label,lo,hi] of bins){const count=groups.filter(group=>group.approved_count>=lo&&group.approved_count<=hi).length;const button=node('button','');button.type='button';button.dataset.bin=label;button.setAttribute('aria-pressed','false');button.title=`${label}개 승인된 걱정 ${count}개`;button.append(node('span',label,'label'),node('strong',`${count}개`));const track=node('span','','track'),fill=node('i','');fill.style.width=`${100*count/maxBin}%`;track.append(fill);button.append(track);button.addEventListener('click',()=>{bin=bin===label?'all':label;renderList()});$('histogram').append(button)}
function filtered(){const query=$('search').value.trim().toLocaleLowerCase();let result=groups.filter(group=>{const range=bins.find(item=>item[0]===bin);return(!range||group.approved_count>=range[1]&&group.approved_count<=range[2])&&(!query||[group.sample_id,group.worry,group.summary,...group.candidates.map(item=>item.quote)].some(value=>value.toLocaleLowerCase().includes(query)))});const sort=$('sort').value;result.sort((a,b)=>sort==='few'?a.approved_count-b.approved_count||a.sample_id.localeCompare(b.sample_id):sort==='many'?b.approved_count-a.approved_count||a.sample_id.localeCompare(b.sample_id):a.sample_id.localeCompare(b.sample_id));return result}
function renderList(){for(const button of $('histogram').children)button.setAttribute('aria-pressed',String(button.dataset.bin===bin));const visible=filtered();$('shown-count').textContent=`(${visible.length})`;if(!visible.some(group=>group.sample_id===selected))selected=visible[0]?.sample_id||null;const list=$('worry-list');list.replaceChildren();for(const group of visible){const button=node('button','', 'worry-item');button.type='button';button.setAttribute('aria-selected',String(group.sample_id===selected));const top=node('div','','item-top');top.append(node('span',group.sample_id,'id'),node('span',`${group.approved_count} / ${group.candidates.length} 승인`,`count${group.approved_count?'':' zero'}`));button.append(top,node('span',group.worry,'excerpt'));button.addEventListener('click',()=>{selected=group.sample_id;renderList()});list.append(button)}if(!visible.length)list.append(node('p','검색 결과가 없습니다.','no-results'));renderDetail()}
function renderDetail(){const group=groups.find(item=>item.sample_id===selected);const detail=$('detail');detail.hidden=!group;if(!group)return;$('detail-id').textContent=group.sample_id;$('detail-worry').textContent=group.worry;$('detail-summary').textContent=group.summary;const meta=$('detail-meta');meta.replaceChildren();meta.append(node('span',`${group.approved_count}개 승인 / ${group.candidates.length}개 판정`));if(group.situation.length)meta.append(node('span',group.situation.join(', ')));
for(const name of ['approved','all'])$('tab-'+name).setAttribute('aria-selected',String(mode===name));const list=$('candidate-list');list.replaceChildren();const candidates=mode==='approved'?group.candidates.filter(item=>item.status==='approved'):group.candidates;if(!candidates.length){list.append(node('p',mode==='approved'?'승인된 명언이 없습니다.':'판정 결과가 없습니다.','no-results'));return}
for(const item of candidates){const article=node('article','', 'candidate'),rank=node('div','','rank');rank.append(node('strong',String(item.rank)),node('span','순위'));article.append(rank);const body=node('div',''),quote=node('div',item.quote,'quote');quote.append(node('span',item.status==='approved'?'적절':item.status==='rejected'?'부적절':'검증 실패',`status ${item.status}`));body.append(quote);body.append(node('div',`#${item.quote_id}${item.author?' · '+item.author:''}`,'byline'));if(item.reason)body.append(node('p',item.reason,'reason'));if(item.risk_flags.length)body.append(node('p',item.risk_flags.join(' · '),'flags'));if(item.response)body.append(node('p',item.response,'response'));article.append(body);list.append(article)}}
for(const name of ['approved','all'])$('tab-'+name).addEventListener('click',()=>{mode=name;renderDetail()});$('search').addEventListener('input',renderList);$('sort').addEventListener('change',renderList);renderList();
</script></body></html>'''


def render(run_dir: Path, output: Path | None = None) -> Path:
    rows = read_jsonl(run_dir / "all_judged_pairs.jsonl")
    if not rows:
        raise ValueError(f"No completed Judge pairs in {run_dir}")
    rows.extend(read_jsonl(run_dir / "failures.jsonl"))
    config_path = run_dir / "run_config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    payload = {
        "run_name": run_dir.name,
        "model": config.get("contract", {}).get("judge_model", "Judge"),
        "groups": group_results(rows),
    }
    embedded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    embedded = embedded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    output = output or run_dir / "review_by_worry.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(PAGE.replace("__DATA__", embedded), encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(render(args.run_dir, args.output))
