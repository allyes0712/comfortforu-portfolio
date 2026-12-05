"""Human blind review of deduplicated, shuffled top-five unions; local JSON export."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random


def build(source):
    data=json.loads(source.read_text(encoding='utf-8'));rng=random.Random(3407)
    buckets=defaultdict(list)
    for row in data['rows']:buckets[row['situation']].append(row)
    keys=sorted(buckets);rng.shuffle(keys)
    for rows in buckets.values():rng.shuffle(rows)
    ordered=[]
    while any(buckets.values()):
        for key in keys:
            if buckets[key]:ordered.append(buckets[key].pop())
    output=[]
    for row in ordered:
        unique={c['quote_id']:c['quote'] for cards in row['top5'].values() for c in cards}
        ids=sorted(unique);rng.shuffle(ids)
        output.append({'sample_id':row['sample_id'],'worry':row['worry'],'situation':row['situation'],
                       'quotes':[{'quote_id':key,'text':unique[key]} for key in ids],
                       'models':{k:[c['quote_id'] for c in cards] for k,cards in row['top5'].items()}})
    return {'fingerprint':hashlib.sha256(source.read_bytes()).hexdigest(),'seed':3407,
            'initial_count':20,'rows':output}


PAGE=r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>명언 추천 · 블라인드 검토</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f4f6f7;color:#263c44;font:15px/1.75 system-ui,"Malgun Gothic",sans-serif}header{background:#183f49;color:white;padding:28px max(20px,calc((100vw - 1050px)/2))}h1{font-size:26px;margin:0}header p{color:#dce9ec;margin:6px 0}main{max-width:1090px;margin:auto;padding:20px}section,.bar,article{background:white;border:1px solid #dae3e6;border-radius:10px;padding:18px;margin-bottom:14px}button,select,textarea{font:inherit;background:white;border:1px solid #b8cbd1;border-radius:7px;padding:9px;color:inherit}button{cursor:pointer}button:disabled{opacity:.4;cursor:default}.primary{background:#196574;color:white}.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center}#query{flex:1;min-width:200px}.worry{position:sticky;top:0;z-index:2;box-shadow:0 3px 10px #00000008}.worry p{white-space:pre-wrap;font-size:17px;margin:8px 0}.muted{font-size:13px;color:#657a82}.quote{font-size:17px;white-space:pre-wrap}.choice{display:flex;flex-wrap:wrap;gap:8px}.choice button.selected{background:#176a79;color:white;border-color:#176a79}.choice button[data-value="inappropriate"].selected{background:#a44433;border-color:#a44433}.choice button[data-value="unsure"].selected{background:#8e681d;border-color:#8e681d}textarea{display:block;width:100%;margin-top:10px;min-height:58px}h2{font-size:19px;margin:0 0 10px}.foot{display:flex;justify-content:space-between;margin:16px 0}.progress{height:7px;background:#e4ecee;border-radius:5px;margin:8px 0}.progress div{height:100%;background:#227b8d;border-radius:5px}.counts{font-weight:600}.notice{color:#806025;background:#fff6df;padding:10px;border-radius:8px}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:9px;border-bottom:1px solid #dce5e8}.table-wrap{overflow:auto}#file{display:none}@media(max-width:700px){main{padding:12px}.worry{position:static}.choice button{flex:1 1 40%}header{padding:22px}}</style></head><body>
<header><h1>명언 추천 · 블라인드 검토</h1><p>모델 이름·점수·기존 판정을 보지 않고, 지금 이 고민에 건네도 되는 문장인지 판단합니다.</p></header><main>
<section><h2>검토 기준</h2><div><b>건넬 만함:</b> 고민에 맞고 도움이 되어 실제 추천에 넣고 싶음.<br><b>적절하지만 추천까지는 아님:</b> 부담스럽거나 해롭지는 않지만 위로·도움은 약함.<br><b>부적절:</b> 상황과 어긋나거나, 감정을 부정·축소하거나, 압박·비난으로 들림.<br><b>판단 보류:</b> 문맥이 부족하거나 우열·적절성을 결정하기 어려움.</div><p class="muted">세 모델의 top 5를 합쳐 중복 명언은 한 번만 보여줍니다. 명언 순서는 무작위이며 순위와 무관합니다. 같은 문장에 같은 판정을 적용해 모델을 공정하게 비교합니다. 이전 비교 화면을 본 고민은 기대가 영향을 줄 수 있으므로, 가능하면 아직 보지 않은 고민부터 검토하세요.</p></section>
<div class="bar"><select id="scope" aria-label="검토 범위"><option value="initial">첫 검토 20개 고민</option><option value="all">전체 97개 고민</option></select><select id="query" aria-label="고민 선택"></select><button id="nextTodo">다음 미완료</button></div>
<div id="status" aria-live="polite"></div><div class="progress"><div id="progress"></div></div>
<section class="worry"><div id="meta" class="muted"></div><p id="worry"></p><span id="localStatus" class="muted"></span></section>
<div id="cards"></div><div class="foot"><button id="prev">이전 고민</button><button id="next" class="primary">다음 고민</button></div>
<section><h2>저장 및 결과 확인</h2><p id="saveStatus" class="muted">기록은 이 브라우저에 임시 저장됩니다. 검토가 끝나면 JSON으로 내보내서 보관하세요. 원본 모델 결과는 변경하지 않습니다.</p><div class="bar"><button id="export" class="primary">검토 기록 JSON 내보내기</button><button id="import">기록 불러오기</button><input id="file" type="file" accept="application/json"><button id="reveal">검토한 고민의 모델별 결과 공개</button></div><p class="muted">모든 명언의 판정을 완료한 고민만 집계합니다. 미평가·판단 보류가 남은 고민은 모든 모델의 집계에서 함께 제외합니다.</p><section id="results" hidden></section></section>
</main><script id="data" type="application/json">__DATA__</script><script>
'use strict';
const D=JSON.parse(document.getElementById('data').textContent),$=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const VALID=['deliverable','acceptable','inappropriate','unsure'];const TITLES=['건넬 만함','적절하지만 추천까지는 아님','부적절','판단 보류'];
const KEY='blind-top5-v1:'+D.fingerprint;let records={},revealed=false,revealedAt=null;
try{const saved=JSON.parse(localStorage.getItem(KEY)||'{}');records=saved.records||{};revealedAt=saved.revealedAt||null;}catch(e){}
function k(sid,qid){return sid+'::'+qid}function record(row,q){return records[k(row.sample_id,q.quote_id)]||{}}
function decided(row,q){return ['deliverable','acceptable','inappropriate'].includes(record(row,q).verdict)}
function done(row){return row.quotes.every(q=>decided(row,q))}function scope(){return $('#scope').value==='all'?D.rows:D.rows.slice(0,D.initial_count)}
function persist(){try{localStorage.setItem(KEY,JSON.stringify({records,revealedAt}));$('#saveStatus').textContent='브라우저 임시 저장 완료. 종료 전 JSON으로 내보내면 다른 환경에서도 이어서 검토할 수 있습니다.'}catch(e){$('#saveStatus').textContent='브라우저 저장을 사용할 수 없습니다. 페이지를 닫기 전에 JSON으로 내보내세요.'}}
function selected(){return D.rows.find(r=>r.sample_id===$('#query').value)}
function refreshOptions(){const current=$('#query').value;$('#query').innerHTML=scope().map((r,i)=>`<option value="${esc(r.sample_id)}">${done(r)?'완료':'미완료'} · ${i+1}. ${esc(r.situation)} · ${esc(r.sample_id)}</option>`).join('');$('#query').value=scope().some(r=>r.sample_id===current)?current:scope()[0].sample_id;render()}
function updateStatus(){const rows=scope(),completed=rows.filter(done).length,total=rows.reduce((n,r)=>n+r.quotes.length,0),n=rows.reduce((n,r)=>n+r.quotes.filter(q=>decided(r,q)).length,0);$('#status').textContent=`고민 ${completed}/${rows.length}개 완료 · 명언 ${n}/${total}개 판정 완료`;$('#progress').style.width=(100*n/total)+'%';const row=selected();if(row)$('#localStatus').textContent=`이 고민: ${row.quotes.filter(q=>decided(row,q)).length}/${row.quotes.length}개 완료`;for(const o of $('#query').options){const r=D.rows.find(x=>x.sample_id===o.value);o.textContent=o.textContent.replace(/^(완료|미완료)/,done(r)?'완료':'미완료')}if(revealed)renderResults()}
function render(){const row=selected();$('#meta').textContent=`${row.situation} · ${row.sample_id}`;$('#worry').textContent=row.worry;
$('#cards').innerHTML=row.quotes.map((q,i)=>{const rec=record(row,q);return `<article data-id="${esc(q.quote_id)}"><div class="muted">후보 ${i+1} · 표시 순서는 무작위</div><p class="quote">${esc(q.text)}</p><div class="choice">${VALID.map((v,j)=>`<button data-value="${v}" aria-pressed="${rec.verdict===v}" class="${rec.verdict===v?'selected':''}">${TITLES[j]}</button>`).join('')}</div><textarea placeholder="선택 이유나 애매한 부분 (선택 사항)" aria-label="검토 메모">${esc(rec.note||'')}</textarea></article>`}).join('');$('#prev').disabled=$('#query').selectedIndex===0;$('#next').disabled=$('#query').selectedIndex===$('#query').options.length-1;updateStatus()}
$('#scope').onchange=refreshOptions;$('#query').onchange=render;$('#prev').onclick=()=>{if($('#query').selectedIndex>0){$('#query').selectedIndex--;render();window.scrollTo(0,0)}};$('#next').onclick=()=>{if($('#query').selectedIndex<$('#query').options.length-1){$('#query').selectedIndex++;render();window.scrollTo(0,0)}};
$('#nextTodo').onclick=()=>{const rows=scope(),idx=rows.findIndex(r=>r.sample_id===$('#query').value);for(let j=1;j<=rows.length;j++){const r=rows[(idx+j)%rows.length];if(!done(r)){$('#query').value=r.sample_id;render();window.scrollTo(0,0);return}}alert('선택한 범위의 검토가 모두 완료되었습니다.')};
$('#cards').onclick=e=>{const value=e.target.dataset.value,card=e.target.closest('[data-id]');if(!value||!card)return;const key=k(selected().sample_id,card.dataset.id);records[key]={...records[key],verdict:value,updated_at:new Date().toISOString(),after_results_revealed:!!revealedAt};card.querySelectorAll('[data-value]').forEach(b=>{b.classList.toggle('selected',b.dataset.value===value);b.setAttribute('aria-pressed',b.dataset.value===value)});persist();updateStatus()};
$('#cards').oninput=e=>{if(e.target.tagName!=='TEXTAREA')return;const card=e.target.closest('[data-id]'),key=k(selected().sample_id,card.dataset.id);records[key]={...records[key],note:e.target.value,updated_at:new Date().toISOString(),after_results_revealed:!!revealedAt};persist()};
function calculate(){const rows=scope().filter(done),names={heuristic:'기존 휴리스틱',cross_linear:'교차 특성 선형 모델',lambdamart:'고민별 LambdaMART'},summary={};for(const [model,title] of Object.entries(names)){let bad=0,anyBad=0,anyGood=0;for(const row of rows){const v=row.models[model].map(id=>records[k(row.sample_id,id)].verdict),n=v.filter(x=>x==='inappropriate').length;bad+=n;anyBad+=n>0?1:0;anyGood+=v.includes('deliverable')?1:0}summary[model]={title,queries:rows.length,inappropriate_quotes:bad,total_quotes:5*rows.length,mean_inappropriate_per_top5:rows.length?bad/rows.length:null,queries_with_inappropriate:anyBad,queries_with_inappropriate_rate:rows.length?anyBad/rows.length:null,queries_with_deliverable:anyGood,queries_with_deliverable_rate:rows.length?anyGood/rows.length:null}}return summary}
function renderResults(){const s=calculate(),n=Object.values(s)[0].queries;$('#results').hidden=false;$('#results').innerHTML=`<h2>동일한 완료 고민 ${n}개 기준</h2>${n?`<div class="table-wrap"><table><thead><tr><th>모델</th><th>Top 5당 부적절 수 ↓</th><th>부적절 포함 고민 ↓</th><th>건넬 만한 명언 포함 고민 ↑</th></tr></thead><tbody>${Object.values(s).map(x=>`<tr><td>${x.title}</td><td>${x.mean_inappropriate_per_top5.toFixed(2)} / 5</td><td>${x.queries_with_inappropriate}/${n} (${(100*x.queries_with_inappropriate_rate).toFixed(1)}%)</td><td>${x.queries_with_deliverable}/${n} (${(100*x.queries_with_deliverable_rate).toFixed(1)}%)</td></tr>`).join('')}</tbody></table></div>`:'아직 모든 명언을 판정한 고민이 없습니다.'}<p class="muted">선택한 검토 범위의 완료 고민만 집계합니다. 부분 검토 표본이므로 전체 97개 고민의 성능으로 일반화하지 마세요.</p><p class="notice">결과를 공개한 이후의 판정에는 공개 후 기록이라는 표시가 저장됩니다. 블라인드 상태를 유지하려면 결과 확인을 검토 마지막에 하세요.</p>`}
$('#reveal').onclick=()=>{if(!scope().some(done)){alert('고민 하나의 모든 명언을 먼저 판정해주세요.');return}if(!revealedAt&&!confirm('모델별 집계 결과를 공개합니다. 이후 검토에 영향을 줄 수 있습니다. 지금 공개할까요?'))return;revealed=true;revealedAt=revealedAt||new Date().toISOString();persist();renderResults()};
$('#export').onclick=()=>{const rows=[];for(const r of D.rows)for(const q of r.quotes){const rec=record(r,q);if(rec.verdict||rec.note)rows.push({sample_id:r.sample_id,quote_id:q.quote_id,...rec})}const data={schema:'blind_top5_review_v1',fingerprint:D.fingerprint,exported_at:new Date().toISOString(),revealed_at:revealedAt,scope:$('#scope').value,records:rows};if(revealed)data.summary=calculate();const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='blind_top5_human_review.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
$('#import').onclick=()=>$('#file').click();$('#file').onchange=async e=>{try{const file=e.target.files[0];if(!file)return;const data=JSON.parse(await file.text());if(data.schema!=='blind_top5_review_v1'||data.fingerprint!==D.fingerprint||!Array.isArray(data.records))throw Error('현재 검토 데이터와 일치하지 않는 파일입니다.');const imported={};for(const r of data.records){const row=D.rows.find(x=>x.sample_id===r.sample_id);if(!row||!row.quotes.some(q=>q.quote_id===r.quote_id)||(r.verdict&&!VALID.includes(r.verdict))||(r.note!==undefined&&typeof r.note!=='string'))throw Error('판정 데이터 형식이 올바르지 않습니다.');imported[k(r.sample_id,r.quote_id)]={verdict:r.verdict,note:r.note||'',updated_at:r.updated_at,after_results_revealed:!!r.after_results_revealed}}records={...records,...imported};revealedAt=revealedAt||data.revealed_at||null;persist();refreshOptions()}catch(err){alert(err.message)}finally{e.target.value=''}};refreshOptions();
</script></body></html>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    data=build(args.source);args.output.mkdir(parents=True,exist_ok=False)
    encoded=json.dumps(data,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (args.output/'blind_review.html').write_text(PAGE.replace('__DATA__',encoded),encoding='utf-8')
    (args.output/'review_manifest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'queries':len(data['rows']),'initial_queries':20,'initial_unique_quotes':sum(len(r['quotes']) for r in data['rows'][:20]),'all_unique_quotes':sum(len(r['quotes']) for r in data['rows'])},ensure_ascii=False))


if __name__=='__main__':main()
