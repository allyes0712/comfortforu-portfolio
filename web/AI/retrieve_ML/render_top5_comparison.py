"""Out-of-fold top five over the FULL safe-link candidate union, including unjudged quotes."""
import argparse
from collections import defaultdict,Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from train_query_ndcg import original_linear,flatten,train_ranker
from train_label_nonlinear import preprocess,transform
from train_label_cross import labels_dict,score as linear_score
from train_pairwise_linear import features,prepare
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from retrieve.records import metadata,safe_ids
from retrieve.rerank import rank_safe_candidates,RerankConfig,normalized

PAGE=r'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>고민별 실제 Top 5 비교</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f3f6f7;color:#263b44;font:15px/1.7 system-ui,"Malgun Gothic",sans-serif}header{padding:26px 32px;background:#183e49;color:white}h1{font-size:25px;margin:0 0 8px}header p{margin:0;color:#d5e7eb}main{max-width:1500px;margin:auto;padding:24px}.controls,.worry,.panel{background:white;padding:18px;border:1px solid #d8e2e6;border-radius:12px;margin-bottom:16px}.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center}select,input,button{font:inherit;padding:8px;border:1px solid #b8cbd2;border-radius:6px;background:white}button{cursor:pointer}#query{flex:1;min-width:260px}input{width:240px}.columns{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.panel{align-self:start}h2{font-size:19px;margin:0 0 12px}.card{border-top:1px solid #e1e7e9;padding:16px 4px}.quote{font-size:16px;white-space:pre-wrap;margin:10px 0}.muted{color:#617780;font-size:13px}.badge{display:inline-block;border-radius:12px;background:#edf2f3;padding:2px 8px;font-size:12px;margin-right:4px}.good{background:#e1f3e8;color:#226641}.bad{background:#ffe7e1;color:#9a3826}.mixed{background:#fff1d6;color:#885b11}.rank{font-weight:700;font-size:18px;color:#196575}.active{background:#fff5d8;outline:2px solid #c39a35;border-radius:7px}.worry p{white-space:pre-wrap;font-size:17px}details{font-size:13px;margin-top:8px}summary{cursor:pointer}.notice{padding:12px 0;font-size:13px;color:#586e76}#labels{font-size:13px}#overlap{margin-bottom:16px}#empty{text-align:center;padding:40px}@media(max-width:950px){.columns{grid-template-columns:1fr}main{padding:12px}header{padding:22px}}</style>
<header><h1>고민별 실제 Top 5 비교</h1><p>기존 휴리스틱 · 교차 특성 선형 모델 · 고민별 LambdaMART</p></header><main>
<div class="notice">각 고민을 학습에서 제외한 평가용 모델로 순위를 계산했습니다. 동일한 검색 후보 전체를 세 모델이 재정렬합니다. 미평가 명언도 포함되며, 기존 Judge 배지는 이번 Top 5를 새로 평가한 결과가 아닙니다.</div>
<div class="controls"><select id="situation" aria-label="상황"><option value="">모든 상황</option></select><input id="search" placeholder="고민 원문·ID 검색" aria-label="검색"><select id="query" aria-label="고민 선택"></select><button id="prev">이전 고민</button><button id="next">다음 고민</button></div>
<div id="empty" hidden>조건에 맞는 고민이 없습니다.</div><div id="view"><section class="worry"><div id="meta" class="muted"></div><p id="worry"></p><div id="labels"></div></section><div id="overlap" class="muted"></div><div class="columns" id="columns"></div></div>
<p class="notice">명언 카드를 누르면 세 결과에서 같은 명언을 강조합니다. 점수의 척도가 모델마다 다르므로, 서로 다른 모델의 점수 크기는 직접 비교하지 마세요. 동점은 quote_id 문자열 순으로 정렬했습니다.</p>
</main><script type="application/json" id="data">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent),$=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const names={heuristic:'기존 휴리스틱',cross_linear:'교차 특성 선형 모델',lambdamart:'고민별 LambdaMART'},states={appropriate:'기존 Judge: 적절',inappropriate:'기존 Judge: 부적절',conflict:'기존 Judge: 판정 흔들림',unjudged:'미평가'},colors={appropriate:'good',inappropriate:'bad',conflict:'mixed',unjudged:''};let selectedQuote=null;
$('#situation').innerHTML+=[...new Set(D.rows.map(r=>r.situation))].sort().map(x=>`<option>${esc(x)}</option>`).join('');
function filter(){const q=$('#search').value.trim().toLowerCase(),s=$('#situation').value;const rows=D.rows.filter(r=>(!s||r.situation===s)&&(!q||(r.sample_id+' '+r.worry).toLowerCase().includes(q)));$('#query').innerHTML=rows.map(r=>`<option value="${esc(r.sample_id)}">${esc(r.situation)} · ${esc(r.sample_id)} · ${esc(r.worry.slice(0,52))}…</option>`).join('');if(rows.length)$('#query').value=rows[0].sample_id;$('#view').hidden=!rows.length;$('#empty').hidden=!!rows.length;render()}
function render(){const row=D.rows.find(r=>r.sample_id===$('#query').value);if(!row)return;selectedQuote=null;$('#meta').textContent=`${row.sample_id} · ${row.situation} · 평가 구간 ${row.fold} · 전체 후보 ${row.candidate_count}개`;
$('#worry').textContent=row.worry;$('#labels').textContent=`상황: ${row.query_labels.situation.join(', ')} / 감정: ${row.query_labels.emotion.join(', ')}`;
$('#overlap').textContent=`선형 모델과 휴리스틱 공통 Top 5: ${row.overlap.linear_vs_heuristic}개 · LambdaMART와 휴리스틱: ${row.overlap.lambdamart_vs_heuristic}개 · 선형 모델과 LambdaMART: ${row.overlap.linear_vs_lambdamart}개`;
$('#columns').innerHTML=Object.entries(names).map(([key,title])=>`<section class="panel"><h2>${title}</h2>${row.top5[key].map((c,i)=>`<article class="card" data-quote="${esc(c.quote_id)}"><span class="rank">${i+1}위</span> <span class="muted">명언 ${esc(c.quote_id)} · 기존 ${c.heuristic_rank}위</span><p class="quote">${esc(c.quote)}</p><span class="badge ${colors[c.judge_status]}">${states[c.judge_status]}</span>${c.heuristic_rank>50?'<span class="badge mixed">기존 상위 50 밖에서 진입</span>':''}<div class="muted">모델 점수 ${c.score.toFixed(4)} · 기존 평가 ${c.judge_observations}회</div><details><summary>명언 라벨·검색 특성</summary><p>상황: ${esc(c.labels.situation.join(', '))}<br>행동: ${esc(c.labels.behavior.join(', '))}<br>지원: ${esc(c.labels.solution.join(', '))}<br>고민 유사도 ${c.worry_similarity.toFixed(3)} / case 유사도 ${c.case_similarity.toFixed(3)} / 연결 고민 ${c.vote_count}개</p></details></article>`).join('')}</section>`).join('');
const idx=$('#query').selectedIndex;$('#prev').disabled=idx<=0;$('#next').disabled=idx>=$('#query').options.length-1;}
$('#situation').onchange=filter;$('#search').oninput=filter;$('#query').onchange=render;
$('#prev').onclick=()=>{if($('#query').selectedIndex>0){$('#query').selectedIndex--;render()}};$('#next').onclick=()=>{if($('#query').selectedIndex<$('#query').options.length-1){$('#query').selectedIndex++;render()}};
$('#columns').onclick=e=>{const c=e.target.closest('[data-quote]');if(!c||e.target.closest('details'))return;selectedQuote=selectedQuote===c.dataset.quote?null:c.dataset.quote;document.querySelectorAll('[data-quote]').forEach(x=>x.classList.toggle('active',x.dataset.quote===selectedQuote))};filter();
</script></html>'''


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',type=Path,required=True)
    parser.add_argument('--linear-run',type=Path,required=True);parser.add_argument('--label-run',type=Path,required=True)
    parser.add_argument('--ndcg-run',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    args.output.mkdir(parents=True,exist_ok=False)
    snapshot=read(args.label_run/'label_snapshot.json');folds=read(args.linear_run/'report.json')['folds']
    graded=read(args.ndcg_run/'graded_candidates.json');ndcg_report=read(args.ndcg_run/'report.json')
    clean,_=prepare(args.batch);queries=read(args.batch/'queries.json');manifest=read(args.batch/'manifest.json')
    index=Path(__file__).resolve().parents[1]/'data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1'
    for name,value in manifest['index_hashes'].items():
        assert hashlib.sha256((index/name).read_bytes()).hexdigest()==value
    worries=[json.loads(s) for s in (index/'worries.jsonl').read_text(encoding='utf-8').splitlines()]
    quotes=[json.loads(s) for s in (index/'quotes.jsonl').read_text(encoding='utf-8').splitlines()]
    wv=normalized(np.load(index/'worry_embeddings.npy'),len(worries));cv=normalized(np.load(index/'quote_case_embeddings.npy'),len(quotes))
    query_vectors=np.load(args.batch/'query_embeddings.npy');links=[safe_ids(w) for w in worries]
    ids=[str(q['quote_id']) for q in quotes];metas=[metadata(q) for q in quotes];quote_meta=dict(zip(ids,metas))
    observations=defaultdict(list);pairs=read(args.batch/'pairs.json');results={r['pair_id']:r for r in read(args.batch/'results.json')}
    for pair in pairs:
        for side in ('a','b'):
            for direction in ('forward','reverse'):
                c=results[pair['pair_id']][direction].get('canonical')
                if c is not None:observations[(pair['sample_id'],pair[side]['quote_id'])].append(c['appropriate_'+side])
    previous_candidates={r['sample_id']:r for r in read(args.batch/'candidates.json')}
    old_predictions={(r['sample_id'],r['quote_id']):r for r in read(args.ndcg_run/'oof_predictions.json')}
    output=[]
    for fold in folds:
        train=[g for g in graded if g['persona_id'] in fold['train_personas']]
        num,labels,y,sizes=flatten(train,snapshot);prep=preprocess(num,num,labels,labels)
        iterations=next(f['best_iteration'] for f in ndcg_report['folds'] if f['fold']==fold['fold'])
        ranker=train_ranker(transform(prep,num,labels),y,sizes,iterations)
        linear=original_linear([r for r in clean if r['persona_id'] in fold['train_personas']],snapshot)
        for i,query in enumerate(queries):
            if query['persona_id'] not in fold['test_personas']:continue
            assert query['persona_id'] not in fold['train_personas']
            ws=np.clip(wv@query_vectors[2*i],-1,1)
            excluded=[j for j,w in enumerate(worries) if w['persona_id']==query['persona_id']];ws[excluded]=-np.inf
            cs=np.clip(cv@query_vectors[2*i+1],-1,1)
            matches,count,nearest=rank_safe_candidates(query,worries,quotes,links,ids,metas,ws,cs,RerankConfig(top_k=len(quotes)))
            assert not set(excluded)&set(nearest)
            prev=previous_candidates[query['sample_id']]
            assert count==prev['candidate_count'] and [r['quote_id'] for r in matches[:50]]==[r['quote_id'] for r in prev['matches']]
            num=np.array([features(c) for c in matches]);labels=[labels_dict(snapshot['queries'][query['sample_id']],quote_meta[c['quote_id']],True) for c in matches]
            scores={'heuristic':np.array([c['final_score'] for c in matches]),'cross_linear':linear_score(linear,num,labels),
                    'lambdamart':ranker.booster_.predict(transform(prep,num,labels))}
            # Replay known held-out predictions to ensure these are the evaluation models, not full-data fits.
            for j,c in enumerate(matches):
                old=old_predictions.get((query['sample_id'],c['quote_id']))
                if old:
                    assert np.isclose(scores['cross_linear'][j],old['scores']['original_pairwise_cross_linear'])
                    assert np.isclose(scores['lambdamart'][j],old['scores']['query_lambdamart'])
            top5={}
            for key,values in scores.items():
                order=sorted(range(len(matches)),key=lambda j:(-values[j],matches[j]['quote_id']))[:5]
                cards=[]
                for j in order:
                    c=matches[j];obs=observations[(query['sample_id'],c['quote_id'])];status='unjudged' if not obs else 'conflict' if len(set(obs))>1 else 'appropriate' if obs[0] else 'inappropriate'
                    cards.append({k:c[k] for k in ('quote_id','quote','worry_similarity','case_similarity','vote_count')})
                    cards[-1].update(score=float(values[j]),heuristic_rank=j+1,judge_status=status,judge_observations=len(obs),labels={k:sorted(v) for k,v in quote_meta[c['quote_id']].items()})
                top5[key]=cards
            sets={k:{c['quote_id'] for c in cards} for k,cards in top5.items()}
            output.append({'sample_id':query['sample_id'],'worry':query['worry'],'situation':query['predicted_situation_primary'],
                           'fold':fold['fold'],'candidate_count':count,'query_labels':{k:sorted(v) for k,v in metadata(query).items()},'top5':top5,
                           'overlap':{'linear_vs_heuristic':len(sets['cross_linear']&sets['heuristic']),
                                      'lambdamart_vs_heuristic':len(sets['lambdamart']&sets['heuristic']),
                                      'linear_vs_lambdamart':len(sets['cross_linear']&sets['lambdamart'])}})
    output.sort(key=lambda r:(r['situation'],r['sample_id']))
    summary={'queries':len(output),'candidate_count_range':[min(r['candidate_count'] for r in output),max(r['candidate_count'] for r in output)],
             'scoring':'Full safe-link candidate union; original same-persona search exclusion; out-of-fold models; no new Judge calls',
             'top5_status_counts':{k:dict(Counter(c['judge_status'] for r in output for c in r['top5'][k])) for k in ('heuristic','cross_linear','lambdamart')}}
    data={'summary':summary,'rows':output}
    (args.output/'top5_comparison.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    encoded=json.dumps(data,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (args.output/'top5_comparison.html').write_text(PAGE.replace('__DATA__',encoded),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
