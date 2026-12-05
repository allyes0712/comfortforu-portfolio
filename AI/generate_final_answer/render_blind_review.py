"""Build a local blind review of complete final-generation results."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

from run_comparison import MODELS, read, write


def build_data(source, seed=3407):
    results = read(source / 'results.json')
    manifest = read(source / 'manifest.json')
    if len(results) != manifest['call_count'] or any(r['status'] != 'ok' for r in results):
        raise ValueError('All generation calls must succeed before creating blind review')
    rng = random.Random(seed)
    rows, mapping = [], {}
    for sid in dict.fromkeys(r['sample_id'] for r in results):
        group = [r for r in results if r['sample_id'] == sid]
        if Counter(r['method'] for r in group) != Counter({m: 1 for m in MODELS}):
            raise ValueError('Each query must have exactly one result per reranker')
        if len({r['worry'] for r in group}) != 1:
            raise ValueError('Worry mismatch')
        rng.shuffle(group)
        cards = []
        for i, result in enumerate(group):
            # Opaque IDs and per-query shuffle; A is not a fixed model across queries.
            card_id = hashlib.sha256((manifest['fingerprint'] + sid + str(i) + str(seed)).encode()).hexdigest()[:20]
            mapping[card_id] = {'method': result['method'], 'job_id': result['job_id']}
            cards.append({'id': card_id, 'label': chr(65+i),
                          'quote': result['result']['selected_quotes'][0]['quote'],
                          'comfort': result['result']['comfort']})
        rows.append({'sample_id': sid, 'worry': group[0]['worry'], 'cards': cards})
    if len(rows) != manifest['query_count']:
        raise ValueError('Query count mismatch')
    data = {'rows': rows, 'mapping': mapping, 'seed': seed, 'names': MODELS,
            'source_fingerprint': manifest['fingerprint']}
    data['fingerprint'] = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return data


PAGE = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>최종 응답 · 블라인드 검토</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f3f6f7;color:#233e48;font:15px/1.8 system-ui,"Malgun Gothic",sans-serif}header{background:#193e49;color:white;padding:25px max(20px,calc((100vw - 1400px)/2))}h1{font-size:26px;margin:0}main{max-width:1440px;margin:auto;padding:20px}section,article,.bar{background:white;border:1px solid #d7e3e7;border-radius:12px;padding:18px;margin-bottom:16px}h2{font-size:19px;margin:0 0 10px}.bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center}button,select,textarea{font:inherit;color:inherit;background:white;border:1px solid #b5c9cf;border-radius:7px;padding:8px}button{cursor:pointer}button:disabled{opacity:.4;cursor:default}button.selected,.primary{background:#1d6b78;color:white}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}article{min-width:0}.quote{border-left:3px solid #719ca5;padding:10px 14px;white-space:pre-wrap}.comfort{background:#eef7f3;padding:16px;border-radius:9px;white-space:pre-wrap;font-size:17px}.choices{display:flex;gap:6px;flex-wrap:wrap}.choices button{flex:1 1 45%;font-size:14px}.choices button[data-value="inappropriate"].selected{background:#a34836}.issues{font-size:13px;margin-top:14px}.issues label{display:block}textarea{width:100%;min-height:80px;margin-top:10px}.muted{font-size:13px;color:#647982}.worry{font-size:18px;white-space:pre-wrap}#query{flex:1;min-width:180px}.progress{height:7px;background:#dce9ec;border-radius:8px;margin-bottom:16px}#progress{height:100%;background:#267c8b}.footer{display:flex;justify-content:space-between;margin:15px 0}table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #dae4e8;padding:10px;text-align:left}.scroll{overflow:auto}#file{display:none}.notice{background:#fff4db;padding:12px;border-radius:8px}@media(max-width:1050px){.grid{grid-template-columns:1fr}main{padding:12px}}</style></head><body>
<header><h1>최종 응답 · 블라인드 검토</h1><div>고민 30개 · 응답 90개 · 명언과 위로를 함께 평가</div></header><main>
<section><h2>검토 기준</h2><p>각 응답의 <b>선택된 명언과 위로 문장 전체</b>를 보고 판단하세요. A/B/C의 모델 배치는 고민마다 무작위입니다. 후보 목록·기존 순위·모델 이름·Judge 판정은 숨겼습니다.</p><p><b>건넬 만함:</b> 실제로 이 응답을 전달하고 싶음.<br><b>무난하지만 아쉬움:</b> 큰 문제는 없지만 피상적이거나 도움은 약함.<br><b>부적절:</b> 억지 해석, 감정 축소, 압박·비난, 근거 없는 단정 등으로 전달하기 어려움.<br><b>판단 보류:</b> 아직 판단하기 어려움. 완료 집계에서 제외됩니다.</p><p class="muted">서로 비슷하거나 같으면 같은 평가를 해도 됩니다. 먼저 본 명언 단독 평가와 달리, 설명을 붙인 최종 응답이 자연스러운지 봐주세요. 앞서 1개 고민의 모델별 응답을 공개했으므로 완전한 초회 블라인드 실험은 아닙니다. 문제 유형과 메모는 선택 사항입니다.</p></section>
<div class="bar"><select id="query" aria-label="고민 선택"></select><button id="nextTodo">다음 미완료</button></div><div id="status" aria-live="polite"></div><div class="progress"><div id="progress"></div></div>
<section><div id="meta" class="muted"></div><p id="worry" class="worry"></p></section><div id="cards" class="grid"></div><div class="footer"><button id="prev">이전 고민</button><button id="next">다음 고민</button></div>
<section><h2>저장 및 결과</h2><p id="saveStatus" class="muted">브라우저에 임시 저장됩니다. 검토 중에도 JSON으로 내보내 보관할 수 있습니다.</p><div class="bar"><button id="export" class="primary">평가 JSON 내보내기</button><button id="import">평가 불러오기</button><input id="file" type="file" accept="application/json"><button id="reveal" disabled>30개 완료 후 결과 공개</button></div><p class="muted">모든 응답 90개의 평가를 완료하기 전에는 모델별 결과를 공개하지 않습니다. 공개 후 수정한 기록에는 표시가 남습니다.</p><section id="results" hidden></section></section>
</main><script id="data" type="application/json">__DATA__</script><script>
'use strict';
const D=JSON.parse(document.getElementById('data').textContent),$=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TITLES={deliverable:'건넬 만함',acceptable:'무난하지만 아쉬움',inappropriate:'부적절',unsure:'판단 보류'},ISSUES={forced_metaphor:'명언·은유를 억지로 연결',unsupported:'말하지 않은 상황·감정 단정',pressure:'훈계·비난·해결책 강요',minimizing:'감정 축소·지나친 낙관',generic:'피상적·고민 핵심과 거리 있음',other:'기타 (메모)'};
const KEY='final-response-review-v1:'+D.fingerprint,validIds=new Set(D.rows.flatMap(r=>r.cards.map(c=>c.id)));let records={},revealedAt=null,index=0;
function validateRecords(input){if(!Array.isArray(input))throw Error('평가 목록 형식 오류');const output={};for(const r of input){if(!r||!validIds.has(r.card_id)||Object.hasOwn(output,r.card_id)||!Object.hasOwn(TITLES,r.verdict)||typeof r.note!=='string'||!Array.isArray(r.issues)||r.issues.some(x=>!Object.hasOwn(ISSUES,x)))throw Error('평가 기록 형식 오류');output[r.card_id]={verdict:r.verdict,issues:[...new Set(r.issues)],note:r.note,updated_at:r.updated_at||null,after_results_revealed:!!r.after_results_revealed};}return output;}
function recordArray(){return Object.entries(records).map(([card_id,r])=>({card_id,...r}));}
try{const saved=JSON.parse(localStorage.getItem(KEY)||'null');if(saved){records=validateRecords(saved.records);revealedAt=saved.revealed_at||null;}}catch(e){$('#saveStatus').textContent='기존 브라우저 기록을 읽지 못했습니다. 내보낸 JSON이 있으면 불러오세요.';}
function decided(id){return ['deliverable','acceptable','inappropriate'].includes(records[id]?.verdict)}
function done(row){return row.cards.every(c=>decided(c.id))}
function allDone(){return D.rows.every(done)}
function persist(){try{localStorage.setItem(KEY,JSON.stringify({records:recordArray(),revealed_at:revealedAt}));$('#saveStatus').textContent='브라우저 임시 저장 완료. 종료 전 JSON으로 내보내세요.';}catch(e){$('#saveStatus').textContent='브라우저 저장 실패. 페이지를 닫기 전에 JSON으로 내보내세요.';}}
function status(){const n=D.rows.flatMap(r=>r.cards).filter(c=>decided(c.id)).length;$('#status').textContent=`고민 ${D.rows.filter(done).length}/${D.rows.length}개 · 응답 ${n}/${validIds.size}개 완료`;$('#progress').style.width=(100*n/validIds.size)+'%';$('#reveal').disabled=!allDone();$('#query').innerHTML=D.rows.map((r,i)=>`<option value="${i}">${done(r)?'완료':'미완료'} · 고민 ${i+1} · ${esc(r.worry.slice(0,40))}…</option>`).join('');$('#query').value=String(index);if(revealedAt&&allDone())showResults();else $('#results').hidden=true;}
function render(){const row=D.rows[index];$('#meta').textContent=`고민 ${index+1} / ${D.rows.length}`;$('#worry').textContent=row.worry;$('#cards').innerHTML=row.cards.map(c=>{const r=records[c.id]||{issues:[]};return `<article data-id="${c.id}"><h2>응답 ${c.label}</h2><p class="quote">${esc(c.quote)}</p><p class="comfort">${esc(c.comfort)}</p><div class="choices">${Object.entries(TITLES).map(([k,v])=>`<button data-value="${k}" aria-pressed="${r.verdict===k}" class="${r.verdict===k?'selected':''}">${v}</button>`).join('')}</div><div class="issues"><b>문제 유형 (선택)</b>${Object.entries(ISSUES).map(([k,v])=>`<label><input type="checkbox" data-issue="${k}" ${r.issues.includes(k)?'checked':''}> ${v}</label>`).join('')}</div><textarea aria-label="응답 ${c.label} 메모" placeholder="좋았던 점·불편했던 표현·판단 이유 (선택)">${esc(r.note||'')}</textarea></article>`}).join('');$('#prev').disabled=index===0;$('#next').disabled=index===D.rows.length-1;status();}
function update(id,change){records[id]={verdict:'unsure',issues:[],note:'',...records[id],...change,updated_at:new Date().toISOString(),after_results_revealed:!!revealedAt};persist();status();}
$('#cards').onclick=e=>{const b=e.target.closest('[data-value]');if(!b)return;const card=b.closest('[data-id]');update(card.dataset.id,{verdict:b.dataset.value});card.querySelectorAll('[data-value]').forEach(x=>{x.classList.toggle('selected',x.dataset.value===b.dataset.value);x.setAttribute('aria-pressed',x.dataset.value===b.dataset.value)});};
$('#cards').onchange=e=>{if(!e.target.dataset.issue)return;const card=e.target.closest('[data-id]');update(card.dataset.id,{issues:[...card.querySelectorAll('[data-issue]:checked')].map(x=>x.dataset.issue)});};
$('#cards').oninput=e=>{if(e.target.tagName==='TEXTAREA')update(e.target.closest('[data-id]').dataset.id,{note:e.target.value});};
function navigate(n){index=n;render();window.scrollTo(0,0)}
$('#query').onchange=()=>navigate(Number($('#query').value));$('#prev').onclick=()=>{if(index>0)navigate(index-1)};$('#next').onclick=()=>{if(index<D.rows.length-1)navigate(index+1)};$('#nextTodo').onclick=()=>{for(let n=1;n<=D.rows.length;n++){const i=(index+n)%D.rows.length;if(!done(D.rows[i])){navigate(i);return}}alert('모든 평가를 완료했습니다. JSON으로 내보내세요.');};
function calculate(){const counts=Object.fromEntries(Object.keys(D.names).map(m=>[m,{deliverable:0,acceptable:0,inappropriate:0,issues:{}}]));for(const row of D.rows.filter(done))for(const c of row.cards){const r=records[c.id],stats=counts[D.mapping[c.id].method];stats[r.verdict]++;for(const issue of r.issues)stats.issues[issue]=(stats.issues[issue]||0)+1;}return counts;}
function showResults(){if(!allDone())return;const counts=calculate();$('#results').hidden=false;$('#results').innerHTML=`<h2>동일한 고민 ${D.rows.length}개 · 최종 응답 평가</h2><div class="scroll"><table><tr><th>리랭커</th><th>건넬 만함</th><th>무난하지만 아쉬움</th><th>부적절</th></tr>${Object.entries(counts).map(([m,s])=>`<tr><th>${D.names[m]}</th>${['deliverable','acceptable','inappropriate'].map(v=>`<td>${s[v]}/${D.rows.length} (${(100*s[v]/D.rows.length).toFixed(1)}%)</td>`).join('')}</tr>`).join('')}</table></div><p class="notice">한 검토자가 기존에 본 30개 고민을 평가한 결과입니다. 최종 응답에 대한 평가이며 명언 단독 평가와 구분하세요.</p>`;}
$('#reveal').onclick=()=>{if(!allDone())return;revealedAt=revealedAt||new Date().toISOString();persist();showResults();};
$('#export').onclick=()=>{const output={schema:'final_response_review_v1',fingerprint:D.fingerprint,exported_at:new Date().toISOString(),revealed_at:revealedAt,records:recordArray()};if(revealedAt&&allDone())output.summary=calculate();const url=URL.createObjectURL(new Blob([JSON.stringify(output,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='final_response_human_review_30.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('#import').onclick=()=>$('#file').click();$('#file').onchange=async e=>{try{const f=e.target.files[0];if(!f)return;const data=JSON.parse(await f.text());if(data.schema!=='final_response_review_v1'||data.fingerprint!==D.fingerprint)throw Error('다른 검토 화면의 평가 파일입니다.');const imported=validateRecords(data.records);records={...records,...imported};revealedAt=revealedAt||data.revealed_at||null;persist();render();}catch(err){alert(err.message)}finally{e.target.value=''}};
render();
</script></body></html>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    data = build_data(args.source)
    write(args.source / 'blind_manifest.json', data)
    encoded = json.dumps(data, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    path = args.source / 'blind_review.html'
    path.write_text(PAGE.replace('__DATA__', encoded), encoding='utf-8')
    print(f'{path.resolve()} ({len(data["rows"])} worries, {len(data["mapping"])} responses)')


if __name__ == '__main__':
    main()
