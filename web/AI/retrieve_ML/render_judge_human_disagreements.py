"""Collect saved Judge observations alongside the final 30-query human review."""
from collections import Counter, defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BATCH = ROOT / 'results/batch_100w_1000pairs_20261003'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def build_data():
    human = read(ROOT / 'blind_top5_human_review_30.json')
    manifest = read(ROOT / 'results/blind_top5_next10_20261003/review_manifest.json')
    assert human['fingerprint'] == manifest['fingerprint']
    queries = {r['sample_id']: r for r in manifest['rows'][:30]}
    results = {r['pair_id']: r for r in read(BATCH / 'results.json')}
    observations = defaultdict(list)
    for pair in read(BATCH / 'pairs.json'):
        if pair['sample_id'] not in queries:
            continue
        for side in ('a', 'b'):
            for direction in ('forward', 'reverse'):
                result = results[pair['pair_id']][direction]
                canonical = result.get('canonical')
                if not canonical:
                    continue
                value = canonical['appropriate_' + side]
                assert isinstance(value, bool)
                # Labels and preference use canonical coordinates; reason stays verbatim.
                observations[(pair['sample_id'], pair[side]['quote_id'])].append({
                    'pair_id': pair['pair_id'], 'direction': direction, 'side': side,
                    'appropriate': value, 'canonical': canonical,
                    'reason': result['judgment']['reason'],
                    'a': {k: pair['a'][k] for k in ('quote_id', 'quote')},
                    'b': {k: pair['b'][k] for k in ('quote_id', 'quote')},
                })
    rows, seen = [], set()
    for record in human['records']:
        sid, qid = record['sample_id'], record['quote_id']
        key = (sid, qid)
        assert key not in seen and sid in queries
        seen.add(key)
        query = queries[sid]
        quote = next(q for q in query['quotes'] if q['quote_id'] == qid)
        obs = observations[key]
        labels = {o['appropriate'] for o in obs}
        status = 'unknown' if not labels else 'unstable' if len(labels) > 1 else 'good' if True in labels else 'bad'
        verdict = record['verdict']
        assert verdict in ('deliverable', 'acceptable', 'inappropriate')
        if status in ('unknown', 'unstable'):
            category = status
        elif status == 'bad' and verdict == 'deliverable':
            category = 'bad_deliverable'
        elif status == 'good' and verdict == 'inappropriate':
            category = 'good_inappropriate'
        elif status == 'bad' and verdict == 'acceptable':
            category = 'bad_acceptable'
        else:
            category = 'agree'
        rows.append({
            'id': sid + '::' + qid, 'sample_id': sid, 'quote_id': qid,
            'worry': query['worry'], 'situation': query['situation'], 'quote': quote['text'],
            'human': verdict, 'note': record.get('note', ''), 'judge': status, 'category': category,
            'observations': obs, 'good_calls': sum(o['appropriate'] for o in obs),
        })
    assert len(rows) == 287 and len({r['sample_id'] for r in rows}) == 30
    counts = dict(Counter(r['category'] for r in rows))
    matrix = {s: dict(Counter(r['human'] for r in rows if r['judge'] == s)) for s in ('good', 'bad', 'unstable', 'unknown')}
    return {'fingerprint': human['fingerprint'], 'rows': rows, 'counts': counts, 'matrix': matrix}


PAGE = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Judge와 사람 평가 · 불일치 검토</title>
<style>*{box-sizing:border-box}body{margin:0;color:#243c46;background:#f3f6f7;font:15px/1.7 system-ui,"Malgun Gothic",sans-serif}header{background:#193f49;color:white;padding:30px max(20px,calc((100vw - 1120px)/2))}h1{font-size:27px;margin:0}header p{color:#d5e6ea}main{max-width:1160px;margin:auto;padding:20px}section,article,.bar{background:white;border:1px solid #d9e3e7;border-radius:12px;padding:20px;margin-bottom:16px}h2{font-size:20px}h3{font-size:16px}.bar{position:sticky;top:0;z-index:1;display:flex;gap:10px;flex-wrap:wrap;box-shadow:0 3px 12px #0001}input,select,button{font:inherit;padding:9px;border:1px solid #aec3cc;border-radius:7px;background:white;color:inherit}input{flex:1;min-width:180px}button,summary{cursor:pointer}.worry{background:#f0f5f7;padding:16px;border-radius:8px;white-space:pre-wrap}.quote{font-size:18px;border-left:4px solid #3e8793;padding:10px 17px;white-space:pre-wrap}.badge{display:inline-block;padding:4px 10px;margin:3px;border-radius:16px;background:#e8eff2;font-size:13px}.bad{background:#ffebe7;color:#943b2a}.good{background:#e3f3eb;color:#236747}.muted{color:#657780;font-size:13px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.evidence{padding:14px;background:#f7f9fa;border-radius:8px;margin:10px 0}.reason{white-space:pre-wrap}table{width:100%;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #dae4e8;text-align:left}.scroll{overflow:auto}.pager{text-align:center;margin:20px}summary{font-weight:600}article{scroll-margin-top:100px}a{color:#236a7c}@media(max-width:700px){main{padding:10px}.grid{grid-template-columns:1fr}.bar{position:static}header{padding:22px}select,input{width:100%}}@media print{.bar,.pager{display:none}article{break-inside:avoid}header{background:white;color:black}}</style></head><body>
<header><h1>Judge와 내 평가가 갈린 사례</h1><p>완료한 30개 고민 · 고유 고민·명언 287건 · 저장된 Gemma4 31B 판정과 직접 평가 대조</p></header><main>
<section><h2>어떻게 묶었나</h2><p>같은 고민·명언에 대한 <b>모든 비교 상대와 정순·역순 판정</b>이 일치할 때만 Judge의 적절·부적절로 분류했습니다. 서로 다른 판정이 한 번이라도 있으면 「Judge 자체 불일치」로 분리했습니다. 미평가 명언은 불일치에 포함하지 않습니다.</p><p>기본 화면은 <b>Judge 부적절 ↔ 내 평가 건넬 만함</b>과 <b>Judge 적절 ↔ 내 평가 부적절</b>입니다. 「적절하지만 추천까지는 아님」과 Judge 부적절의 차이는 별도 분류했습니다. Judge의 적절 판정은 건넬 만함을 뜻하지 않으므로, 추천까지는 아니라는 평가만으로 불일치로 보지 않았습니다.</p><div id="matrix" class="scroll"></div><p class="muted">집계 단위는 고유 고민·명언입니다. 같은 명언이라도 고민이 다르면 별도 건입니다. 사람 평가는 원래 명언별 판정이고 Judge는 두 명언을 비교한 판정이므로, 아래 비교 상대와 이유까지 함께 보세요. 원본 판정은 수정하지 않습니다.</p></section>
<div class="bar"><select id="filter" aria-label="불일치 유형"></select><select id="situation" aria-label="상황"><option value="">모든 상황</option></select><input id="search" placeholder="고민·명언·Judge 이유·ID 검색" aria-label="검색"></div><p id="count" aria-live="polite"></p><div id="list"></div><div class="pager"><button id="prev">이전</button> <span id="page"></span> <button id="next">다음</button></div>
<p class="muted">근거: <a href="../../blind_top5_human_review_30.json">사람 평가 원본</a> · <a href="../batch_100w_1000pairs_20261003/review.html">Judge 비교쌍 검토</a> · <a href="disagreements.json">대조 데이터 JSON</a></p></main>
<script id="data" type="application/json">__DATA__</script><script>
'use strict';
const D=JSON.parse(document.getElementById('data').textContent),$=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const human={deliverable:'건넬 만함',acceptable:'적절하지만 추천까지는 아님',inappropriate:'부적절'},judge={good:'일관되게 적절',bad:'일관되게 부적절',unstable:'Judge 자체 불일치',unknown:'Judge 미평가'};
const categories={bad_deliverable:'Judge 부적절 → 내 평가 건넬 만함',good_inappropriate:'Judge 적절 → 내 평가 부적절',bad_acceptable:'Judge 부적절 → 내 평가 적절·추천 아님',unstable:'Judge 자체 불일치',unknown:'Judge 미평가',agree:'적절성 일치'};
const strong=D.rows.filter(r=>['bad_deliverable','good_inappropriate'].includes(r.category)).length;
$('#filter').innerHTML=[['strong','핵심 불일치 · '+strong+'건'],...Object.entries(categories).map(([k,v])=>[k,v+' · '+(D.counts[k]||0)+'건']),['all','전체 · 287건']].map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');
$('#situation').innerHTML+=[...new Set(D.rows.map(r=>r.situation))].sort().map(s=>`<option>${esc(s)}</option>`).join('');
$('#matrix').innerHTML=`<table><thead><tr><th>Judge 판정</th>${Object.values(human).map(v=>`<th>내 평가: ${v}</th>`).join('')}<th>계</th></tr></thead><tbody>${Object.entries(judge).map(([k,v])=>`<tr><th>${v}</th>${Object.keys(human).map(h=>`<td>${D.matrix[k][h]||0}</td>`).join('')}<td>${Object.values(D.matrix[k]).reduce((a,b)=>a+b,0)}</td></tr>`).join('')}</tbody></table>`;
let page=0;const size=8;
function evidence(o){const reverse=o.direction==='reverse',c=o.canonical;return `<div class="evidence"><b>${esc(o.pair_id)} · ${reverse?'역순':'정순'}</b><p class="muted">${reverse?'입력 A=원래 B, 입력 B=원래 A. 아래 적절성·선호는 원래 순서로 환산했습니다. 이유 원문 속 A/B는 입력 기준입니다.':'입력 A/B는 원래 순서와 같습니다.'} 검토 명언은 원래 ${o.side.toUpperCase()}입니다.</p><span class="badge ${o.appropriate?'good':'bad'}">검토 명언: ${o.appropriate?'적절':'부적절'}</span><span class="badge">원래 A ${c.appropriate_a?'적절':'부적절'} · 원래 B ${c.appropriate_b?'적절':'부적절'} · ${c.choice==='tie'?'동점':c.choice+' 선호'}</span><p class="muted">선호 차이 ${c.strength} · 확신도가 아님</p><p class="reason">${esc(o.reason)}</p></div>`}
function card(r){const pairs=[...new Set(r.observations.map(o=>o.pair_id))];return `<article id="${esc(r.id)}"><h2>${esc(categories[r.category])}</h2><p class="muted">${esc(r.situation)} · ${esc(r.sample_id)} · 명언 ${esc(r.quote_id)}</p><div class="worry">${esc(r.worry)}</div><p class="quote">${esc(r.quote)}</p><span class="badge ${r.human==='inappropriate'?'bad':'good'}">내 평가: ${human[r.human]}</span><span class="badge">Judge: ${judge[r.judge]}</span><p class="muted">관측 ${pairs.length}쌍 / ${r.observations.length}회 · 적절 ${r.good_calls}회 · 부적절 ${r.observations.length-r.good_calls}회</p>${r.note?`<p>당시 내 메모: ${esc(r.note)}</p>`:'<p class="muted">당시 내 평가 이유 메모 없음</p>'}${pairs.map((id,i)=>{const obs=r.observations.filter(o=>o.pair_id===id),p=obs[0];return `<details ${i===0?'open':''}><summary>${esc(id)} · 비교 상대와 Judge 이유 (${obs.length}회)</summary><div class="grid">${['a','b'].map(s=>`<div><h3>원래 ${s.toUpperCase()} · 명언 ${esc(p[s].quote_id)} ${s===p.side?'· 검토 대상':'· 비교 상대'}</h3><p class="reason">${esc(p[s].quote)}</p></div>`).join('')}</div><div class="grid">${obs.map(evidence).join('')}</div></details>`}).join('')}</article>`}
function render(){const f=$('#filter').value,s=$('#situation').value,q=$('#search').value.trim().toLowerCase();const rows=D.rows.filter(r=>(f==='all'||(f==='strong'?['bad_deliverable','good_inappropriate'].includes(r.category):r.category===f))&&(!s||r.situation===s)&&(!q||JSON.stringify(r).toLowerCase().includes(q)));const pages=Math.max(1,Math.ceil(rows.length/size));page=Math.min(page,pages-1);$('#count').textContent=`${rows.length}건 · ${new Set(rows.map(r=>r.sample_id)).size}개 고민`;$('#list').innerHTML=rows.slice(page*size,(page+1)*size).map(card).join('')||'<section>해당하는 사례가 없습니다.</section>';$('#page').textContent=`${page+1} / ${pages}`;$('#prev').disabled=page===0;$('#next').disabled=page===pages-1;}
for(const id of ['filter','situation','search'])$('#'+id).addEventListener(id==='search'?'input':'change',()=>{page=0;render()});
$('#prev').onclick=()=>{page--;render();window.scrollTo(0,0)};$('#next').onclick=()=>{page++;render();window.scrollTo(0,0)};render();
</script></body></html>'''


def main():
    data = build_data()
    out = ROOT / 'results/judge_human_disagreements_20261003'
    out.mkdir(exist_ok=True)
    encoded = json.dumps(data, ensure_ascii=False)
    (out / 'disagreements.json').write_text(encoded, encoding='utf-8')
    safe = encoded.replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    (out / 'review.html').write_text(PAGE.replace('__DATA__', safe), encoding='utf-8')
    print(json.dumps({'counts': data['counts'], 'matrix': data['matrix'], 'html': str(out / 'review.html')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
