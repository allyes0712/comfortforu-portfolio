"""Build a self-contained, filterable human review page from a Judge batch."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path


def build_data(root):
    read = lambda name: json.loads((root / name).read_text(encoding='utf-8'))
    pairs, results = read('pairs.json'), read('results.json')
    by_id = {r['pair_id']: r for r in results}
    rows, occurrences = [], defaultdict(list)
    strict_labels = defaultdict(set)
    for pair in pairs:
        result = by_id[pair['pair_id']]
        row = {k: pair[k] for k in ('pair_id', 'sample_id', 'worry', 'situation', 'comparison')}
        row['a'], row['b'] = [{k: pair[s][k] for k in ('quote_id', 'quote', 'rank')} for s in ('a', 'b')]
        for direction in ('forward', 'reverse'):
            rec = result[direction]
            row[direction] = {k: rec.get(k) for k in ('judgment', 'canonical', 'error')}
        row['checks'] = result['comparison']
        f, r = row['forward']['canonical'], row['reverse']['canonical']
        if not row['checks']['valid']:
            row['category'] = 'invalid'
        elif row['checks']['usable_strict_preference']:
            row['category'] = 'both_good' if f['appropriate_a'] and f['appropriate_b'] else 'one_good'
        elif row['checks']['preference_consistent'] and row['checks']['appropriateness_consistent']:
            row['category'] = 'both_bad' if not f['appropriate_a'] and not f['appropriate_b'] else 'tie'
        else:
            row['category'] = 'inconsistent'
        for side in ('a', 'b'):
            key = (row['sample_id'], row[side]['quote_id'])
            if f and r:
                occurrences[key].append({'pair_id': row['pair_id'], 'side': side,
                                         'forward': f['appropriate_'+side], 'reverse': r['appropriate_'+side],
                                         'quote': row[side]['quote'], 'worry': row['worry']})
                if row['checks'].get('usable_strict_preference'):
                    strict_labels[key].add(f['appropriate_'+side])
        rows.append(row)
    conflict_keys = {k for k, values in strict_labels.items() if len(values) > 1}
    for row in rows:
        row['cross_conflict'] = row['checks'].get('usable_strict_preference', False) and any(
            (row['sample_id'], row[s]['quote_id']) in conflict_keys for s in ('a', 'b'))
    conflicts = [{'sample_id': k[0], 'quote_id': k[1], 'quote': occurrences[k][0]['quote'],
                  'worry': occurrences[k][0]['worry'], 'occurrences': occurrences[k]} for k in sorted(conflict_keys)]
    # Conservative proposal pool: every observed judgment for this worry/quote must be appropriate.
    pools = defaultdict(list)
    for (sample_id, quote_id), items in occurrences.items():
        if all(x['forward'] and x['reverse'] for x in items):
            pools[sample_id].append({'quote_id': quote_id, 'quote': items[0]['quote'], 'observations': len(items)})
    compared = {(r['sample_id'], tuple(sorted((r['a']['quote_id'], r['b']['quote_id'])))) for r in rows}
    proposals = []
    worry_by_id = {r['sample_id']: r['worry'] for r in rows}
    for sid, quotes in sorted(pools.items()):
        pending = []
        for i, a in enumerate(quotes):
            for b in quotes[i+1:]:
                if (sid, tuple(sorted((a['quote_id'], b['quote_id'])))) not in compared:
                    pending.append([a['quote_id'], b['quote_id']])
        if pending:
            proposals.append({'sample_id': sid, 'worry': worry_by_id[sid], 'quotes': quotes, 'pending': pending})
    return {'batch': root.name, 'fingerprint': hashlib.sha256((root / 'pairs.json').read_bytes()).hexdigest(),
            'summary': read('summary.json'), 'rows': rows, 'conflicts': conflicts, 'proposals': proposals}


PAGE = r'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>명언 선호 Judge · 검토</title><style>
:root{font-family:system-ui,-apple-system,"Malgun Gothic",sans-serif;color:#20313a;background:#f4f6f7;font-size:15px}*{box-sizing:border-box}body{margin:0}header{background:#173d48;color:white;padding:30px max(24px,calc((100vw - 1240px)/2))}h1{font-size:26px;margin:0 0 10px}p{line-height:1.7}header p{color:#d5e4e7;margin:6px 0}main{max-width:1288px;margin:auto;padding:24px}.stats{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:22px}.stat,article,.toolbar,.intro{background:white;border:1px solid #dce3e5;border-radius:12px;padding:18px}.stat strong{display:block;font-size:26px;color:#176777}.stat span{font-size:13px;color:#586c74}nav{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}button,select,input,textarea{font:inherit;border:1px solid #b6c8ce;border-radius:7px;padding:9px 12px;background:white;color:#20313a}button{cursor:pointer}button.active,button.primary{background:#176777;color:white;border-color:#176777}button:disabled{opacity:.45;cursor:default}.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;position:sticky;top:0;z-index:2;box-shadow:0 4px 12px #00000006}input{min-width:260px;flex:1}article{margin:16px 0;scroll-margin-top:120px}h2{font-size:18px;margin:0 0 10px}h3{font-size:15px}.muted{color:#62747c;font-size:13px}.badge{display:inline-block;border-radius:20px;padding:4px 9px;font-size:12px;background:#e8f1f3;margin:0 4px 4px 0}.warn{background:#fff0d8;color:#8c5100}.bad{background:#fde8e4;color:#a53b2b}.good{background:#e3f3eb;color:#23724a}.worry{background:#f1f5f6;padding:15px;border-radius:8px;white-space:pre-wrap}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.quote{border-left:3px solid #81aeb5;padding:8px 14px;line-height:1.8;white-space:pre-wrap}.judge{background:#fafbfc;padding:14px;border-radius:8px}.judge p{margin:8px 0;white-space:pre-wrap}.review{border-top:1px solid #e0e7e9;margin-top:16px;padding-top:14px;display:flex;gap:10px;flex-wrap:wrap}.review textarea{width:100%;min-height:60px}.pager{display:flex;align-items:center;justify-content:center;gap:16px;padding:16px}.empty{text-align:center;padding:50px;color:#647780}details{margin-top:12px}summary{cursor:pointer}.occ{padding:10px 0;border-bottom:1px solid #e6edef}a{color:#176777}label{font-size:13px}#notice{font-size:13px;color:#65767c}.intro{margin:14px 0;line-height:1.8}#file{display:none}@media(max-width:760px){.stats{grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:1fr}.toolbar{position:static}main{padding:14px}header{padding:24px}input{min-width:150px;width:100%}}
</style></head><body><header><h1>명언 선호 Judge · 검토</h1><p>Gemma4 31B · 고민 100개 · 비교 1,000쌍 · 순서 교환 2,000회</p><p>불일치 사례를 확인한 뒤, 적절한 명언끼리 추가 비교할 대상을 검토하세요.</p></header><main>
<div class="stats" id="stats"></div>
<nav id="tabs"><button data-tab="pairs" class="active">비교쌍 검토</button><button data-tab="conflicts">명언별 적절성 모순</button><button data-tab="proposals">추가 비교 후보</button></nav>
<div class="intro" id="intro"></div>
<div class="toolbar"><select id="filter" aria-label="판정 분류"></select><select id="situation" aria-label="고민 상황"><option value="">모든 상황</option></select><input id="search" placeholder="고민·명언·ID 검색" aria-label="검색"><select id="reviewFilter" aria-label="검토 상태"><option value="">검토 상태 전체</option><option value="todo">미검토</option><option value="done">검토 기록 있음</option></select><button id="export">검토 기록 내보내기</button><button id="import">기록 불러오기</button><input type="file" id="file" accept="application/json"></div>
<p id="notice">검토 기록은 이 브라우저에 임시 저장됩니다. 보관·공유하려면 JSON으로 내보내세요. 원본 Judge 결과는 변경하지 않습니다.</p>
<div id="count" class="muted" aria-live="polite"></div><section id="list"></section><div class="pager"><button id="prev">이전</button><span id="page"></span><button id="next">다음</button></div>
</main><script id="data" type="application/json">__DATA__</script><script>
'use strict';
const D=JSON.parse(document.getElementById('data').textContent), $=s=>document.querySelector(s), esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const names={inconsistent:'순서 교환 불일치',both_good:'둘 다 적절 · 선호 확정',one_good:'한쪽만 적절 · 선호 확정',both_bad:'둘 다 부적절',tie:'둘 다 적절 · 동점',invalid:'출력 오류'};
const options=[['inconsistent','순서 교환 불일치'],['cross','비교 상대에 따른 모순 영향'],['both_good','둘 다 적절 · 선호 확정'],['one_good','한쪽만 적절 · 선호 확정'],['clean','모순 영향 없는 승패'],['both_bad','둘 다 부적절'],['all','전체 비교쌍']];
const storageKey='persona-review:'+D.fingerprint;let notes={};try{notes=JSON.parse(localStorage.getItem(storageKey)||'{}')}catch(e){}
let tab='pairs',page=0;const size=15;
const totalProposals=D.proposals.reduce((n,x)=>n+x.pending.length,0);
$('#stats').innerHTML=[['83.5%','순서 교환 선호 일치'],['618쌍','일관된 승패 · 모순 영향 포함'],['219쌍','선호 또는 적절성 불일치'],['56건','고민·명언별 적절성 모순'],[totalProposals+'쌍','추가 비교 가능한 미평가 조합']].map(([n,t])=>`<div class="stat"><strong>${n}</strong><span>${t}</span></div>`).join('');
$('#filter').innerHTML=options.map(([v,t])=>`<option value="${v}">${t}</option>`).join('');
$('#situation').innerHTML+= [...new Set(D.rows.map(r=>r.situation))].sort().map(s=>`<option>${esc(s)}</option>`).join('');
function recordForm(key){const n=notes[key]||{};return `<div class="review" data-key="${esc(key)}"><label>사람 검토 <select data-field="decision">${[['','미검토'],['A','A가 더 적절'],['B','B가 더 적절'],['tie','둘 다 적절 · 우열 없음'],['neither','둘 다 부적절'],['rejudge','재평가 필요']].map(([v,t])=>`<option value="${v}" ${n.decision===v?'selected':''}>${t}</option>`).join('')}</select></label><label>A 적절성 <select data-field="appropriate_a">${appOptions(n.appropriate_a)}</select></label><label>B 적절성 <select data-field="appropriate_b">${appOptions(n.appropriate_b)}</select></label><textarea data-field="note" placeholder="판정 이유, 부담스러운 표현, 추가 비교 의견">${esc(n.note||'')}</textarea></div>`}
function appOptions(v){return [['','미정'],['yes','적절'],['no','부적절']].map(([k,t])=>`<option value="${k}" ${v===k?'selected':''}>${t}</option>`).join('')}
function judgement(row,key){const j=row[key],c=j.canonical,raw=j.judgment;if(!c)return `<div class="judge">${esc(j.error)}</div>`;const reverse=key==='reverse';return `<div class="judge"><b>${reverse?'역순 평가':'정순 평가'}</b><p class="muted">${reverse?'모델 입력 A=원래 B, 입력 B=원래 A. 아래 결과는 원래 A/B로 환산했습니다.':'원래 A/B 순서 그대로 평가했습니다.'}</p><span class="badge">${c.choice==='tie'?'동점':c.choice+' 선택'}</span><span class="badge ${c.appropriate_a?'good':'bad'}">A ${c.appropriate_a?'적절':'부적절'}</span><span class="badge ${c.appropriate_b?'good':'bad'}">B ${c.appropriate_b?'적절':'부적절'}</span><p class="muted">선호 차이 ${c.strength} · 확신도 아님</p><details open><summary>모델 이유 ${reverse?'(원문 속 A/B는 뒤바뀐 입력 기준)':''}</summary><p>${esc(raw.reason)}</p></details></div>`}
function card(r){return `<article id="${esc(r.pair_id)}"><h2>${esc(r.pair_id)} <span class="muted">${esc(r.sample_id)} · ${esc(r.situation)}</span></h2><span class="badge ${r.category==='inconsistent'?'bad':''}">${names[r.category]}</span>${r.cross_conflict?'<span class="badge warn">비교 상대에 따른 적절성 모순 영향</span>':''}<p class="worry">${esc(r.worry)}</p><div class="grid">${['a','b'].map(s=>`<div><h3>${s.toUpperCase()} · 명언 ${esc(r[s].quote_id)} <span class="muted">기존 ${r[s].rank}위</span></h3><div class="quote">${esc(r[s].quote)}</div></div>`).join('')}</div><div class="grid">${judgement(r,'forward')}${judgement(r,'reverse')}</div>${recordForm(r.pair_id)}</article>`}
function conflictCard(x){return `<article><h2>${esc(x.sample_id)} · 명언 ${esc(x.quote_id)}</h2><p class="worry">${esc(x.worry)}</p><div class="quote">${esc(x.quote)}</div><p>이 고민에서 같은 명언을 평가한 모든 비교입니다. 각 비교의 상세 화면에서 판정과 메모를 남길 수 있습니다.</p>${x.occurrences.map(o=>`<div class="occ"><button data-open="${esc(o.pair_id)}">${esc(o.pair_id)} 보기</button> 원래 ${o.side.toUpperCase()} · 정순 ${o.forward?'적절':'부적절'} / 역순 ${o.reverse?'적절':'부적절'}</div>`).join('')}</article>`}
function proposalCard(x){return `<article><h2>${esc(x.sample_id)} · 새 비교 ${x.pending.length}쌍</h2><p class="worry">${esc(x.worry)}</p><p class="muted">아래 명언은 이 고민에서 관측된 모든 정순·역순 평가에서 적절 판정을 받았습니다. 사람 검증이나 새 쌍의 선호 판정은 아직 없습니다.</p>${x.quotes.map(q=>`<p><b>명언 ${esc(q.quote_id)}</b> <span class="muted">기존 ${q.observations}쌍에서 관측</span><br>${esc(q.quote)}</p>`).join('')}<details><summary>미평가 조합 ${x.pending.length}쌍 확인</summary><p>${x.pending.map(p=>p.map(esc).join(' ↔ ')).join(' · ')}</p></details></article>`}
function hasNote(key){const n=notes[key];return n&&Object.entries(n).some(([k,v])=>k!=='updated_at'&&Boolean(v))}
function render(){let items=tab==='pairs'?D.rows:tab==='conflicts'?D.conflicts:D.proposals;const q=$('#search').value.trim().toLowerCase(),s=$('#situation').value,f=$('#filter').value,rf=$('#reviewFilter').value;
if(tab==='pairs'){items=items.filter(r=>f==='all'||f==='cross'&&r.cross_conflict||f==='clean'&&r.checks.usable_strict_preference&&!r.cross_conflict||r.category===f);if(s)items=items.filter(r=>r.situation===s);if(rf)items=items.filter(r=>rf==='done'?hasNote(r.pair_id):!hasNote(r.pair_id));}
if(q)items=items.filter(r=>JSON.stringify(r).toLowerCase().includes(q));page=Math.min(page,Math.max(0,Math.ceil(items.length/size)-1));$('#count').textContent=`${items.length}건 · 검토 기록 ${Object.keys(notes).filter(hasNote).length}쌍`;
$('#list').innerHTML=items.slice(page*size,(page+1)*size).map(tab==='pairs'?card:tab==='conflicts'?conflictCard:proposalCard).join('')||'<div class="empty">조건에 맞는 항목이 없습니다.</div>';
$('#page').textContent=`${page+1} / ${Math.max(1,Math.ceil(items.length/size))}`;$('#prev').disabled=page===0;$('#next').disabled=(page+1)*size>=items.length;
$('#intro').innerHTML=tab==='pairs'?'권장 순서: <b>순서 교환 불일치 → 비교 상대에 따른 모순 → 둘 다 적절한 83쌍</b>. A/B 표시는 항상 최초 비교쌍을 기준으로 합니다. 618쌍 중 모순 영향 135쌍을 제외한 483쌍도 필터로 확인할 수 있습니다.':tab==='conflicts'?'순서 검증을 통과한 승패 안에서도 같은 고민·명언의 적절성이 달라진 <b>56건</b>입니다. 관련 비교를 함께 보고, 상대 후보의 영향인지 맥락 해석의 차이인지 확인하세요.':`기존 평가에서 <b>항상 적절하다고 판정된 명언</b>만 고민별로 모으고, 이미 비교한 조합은 제외했습니다. ${D.proposals.length}개 고민에서 ${totalProposals}쌍을 추가 비교할 수 있습니다. 아직 Judge를 추가 실행하지 않았습니다.`;
}
function setTab(t){tab=t;page=0;$('#search').value='';$('#filter').hidden=$('#situation').hidden=$('#reviewFilter').hidden=t!=='pairs';document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===t));render()}
$('#tabs').addEventListener('click',e=>{if(e.target.dataset.tab)setTab(e.target.dataset.tab)});
['filter','situation','search','reviewFilter'].forEach(id=>$('#'+id).addEventListener(id==='search'?'input':'change',()=>{page=0;render()}));
$('#prev').onclick=()=>{page--;render();window.scrollTo(0,0)};$('#next').onclick=()=>{page++;render();window.scrollTo(0,0)};
$('#list').addEventListener('click',e=>{if(e.target.dataset.open){setTab('pairs');$('#filter').value='all';$('#situation').value='';$('#reviewFilter').value='';$('#search').value=e.target.dataset.open;render();window.scrollTo(0,0)}});
$('#list').addEventListener('input',e=>{const field=e.target.dataset.field,form=e.target.closest('[data-key]');if(!field||!form)return;const key=form.dataset.key;notes[key]={...notes[key],[field]:e.target.value,updated_at:new Date().toISOString()};try{localStorage.setItem(storageKey,JSON.stringify(notes));$('#notice').textContent='검토 기록 임시 저장됨 · 보관하려면 JSON으로 내보내세요.'}catch(err){$('#notice').textContent='브라우저 저장을 사용할 수 없습니다. 페이지를 닫기 전에 JSON으로 내보내세요.'}});
$('#export').onclick=()=>{const records=D.rows.filter(r=>hasNote(r.pair_id)).map(r=>({pair_id:r.pair_id,sample_id:r.sample_id,quote_a:r.a.quote_id,quote_b:r.b.quote_id,...notes[r.pair_id]}));const blob=new Blob([JSON.stringify({batch:D.batch,fingerprint:D.fingerprint,exported_at:new Date().toISOString(),records},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=D.batch+'_human_review.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
$('#import').onclick=()=>$('#file').click();$('#file').onchange=async e=>{try{const file=e.target.files[0];if(!file)return;const data=JSON.parse(await file.text());if(data.fingerprint!==D.fingerprint||!Array.isArray(data.records))throw Error('현재 배치의 검토 파일이 아닙니다.');const imported={};for(const r of data.records){const original=D.rows.find(x=>x.pair_id===r.pair_id);if(!original||r.quote_a!==original.a.quote_id||r.quote_b!==original.b.quote_id)throw Error('비교쌍 ID가 일치하지 않습니다.');if(!['','A','B','tie','neither','rejudge'].includes(r.decision||'')||!['','yes','no'].includes(r.appropriate_a||'')||!['','yes','no'].includes(r.appropriate_b||'')||typeof(r.note||'')!=='string')throw Error('검토 값의 형식이 올바르지 않습니다.');imported[r.pair_id]={decision:r.decision||'',appropriate_a:r.appropriate_a||'',appropriate_b:r.appropriate_b||'',note:r.note||'',updated_at:r.updated_at};}notes={...notes,...imported};try{localStorage.setItem(storageKey,JSON.stringify(notes))}catch(err){}render();$('#notice').textContent=`${data.records.length}건의 검토 기록을 불러왔습니다.`}catch(err){alert(err.message)}finally{e.target.value=''}};
render();
</script></body></html>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('batch', type=Path)
    args = parser.parse_args()
    data = build_data(args.batch)
    encoded = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    path = args.batch / 'review.html'
    path.write_text(PAGE.replace('__DATA__', encoded), encoding='utf-8')
    (args.batch / 'additional_pair_candidates.json').write_text(json.dumps(data['proposals'], ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'html': str(path), 'rows': len(data['rows']), 'conflicts': len(data['conflicts']),
                      'proposal_worries': len(data['proposals']), 'new_pairs': sum(len(x['pending']) for x in data['proposals'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
