"""Generate a Korean experiment report directly from frozen evaluation artifacts."""
import html
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
RESULTS=ROOT/'results'
read=lambda path:json.loads(path.read_text(encoding='utf-8'))
esc=lambda x:html.escape(str(x))


def table(headers,rows):
    return '<div class="table"><table><thead><tr>'+''.join(f'<th>{esc(x)}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'


def final_response_section(data,names):
    n=data['queries']
    parts=['''<section id="final-response"><h2>최종 응답 블라인드 평가</h2><h3>후보 추천부터 최종 응답까지</h3><p>명언 단독 평가 이후, 서비스의 마지막 LLM 단계가 후보 차이를 얼마나 보완하는지 확인했다. 기존에 검토한 동일한 고민 30개에 대해 세 리랭커의 top 5를 각각 별도 입력하여 최종 응답 90개를 생성했다. 각 고민을 학습에서 제외한 평가용 후보를 그대로 사용했으며, 후보 순서를 유지했다.</p><p><code>AI/generate_final_answer/prompt.md</code>의 원본 프롬프트로 후보 선택·제외, 선택 명언 재정렬, 최종 1위 기반 위로 생성을 한 번에 수행했다. 입력에는 고민 원문과 명언 텍스트 5개만 포함하고 모델 이름·점수·사람 및 Judge 판정은 제공하지 않았다.</p><p>로컬 Ollama의 <code>gemma4:31b</code>, temperature=0, seed=3407, think=false, context=8192, 최대 생성 2048토큰을 사용했다. 90회 모두 완료되어 선택 인덱스·중복·연속 순위·비어 있지 않은 응답 등의 형식 검증을 통과했다. 형식 통과는 의미 적합성이나 응답 안전성을 보장하지 않는다.</p><div class="callout limit">원본 프롬프트의 ‘최소 1개 선택’ 조건을 유지했다. 따라서 후보가 모두 부적절하더라도 전부 제외하는 기능은 없다. 여기서 최종 필터링은 생성 LLM 내부의 후보 선택·제외를 뜻하며, 생성된 응답에 별도의 Judge를 다시 적용하지 않았다.</div><h3>검토 절차</h3><p>고민마다 세 응답을 A/B/C로 무작위 배치하고 모델명·후보 순위·Judge 판정을 숨겼다. 사용자 1인이 선택된 명언과 위로 문장 전체를 함께 읽고 ‘건넬 만함’, ‘무난하지만 아쉬움’, ‘부적절’, ‘판단 보류’로 평가했다. 모든 90개 응답을 보류 없이 평가해야 집계 공개 버튼이 활성화되도록 했다.</p>''']
    parts.append(f'<p>최종 파일에는 {data["ratings"]}개 판정이 있으며 판단 보류는 없다. 결과 공개 시각은 기록되지 않았고 공개 후 수정 표시는 {data["after_reveal_records"]}개다. 이번 화면의 집계를 공개하기 전에 평가한 기록이다. 문제 유형 표시와 이유 메모는 각각 {data["issues_count"]}개, {data["notes_count"]}개였다.</p><h3>모델별 최종 응답 품질</h3>')
    parts.append(table(['리랭커','건넬 만함','무난하지만 아쉬움','부적절'],[[names[m],*[f'{c.get(k,0)}/{n} ({100*c.get(k,0)/n:.1f}%)' for k in ('deliverable','acceptable','inappropriate')]] for m,c in data['totals'].items()]))
    parts.append('<p>휴리스틱과 교차 특성 선형 모델은 건넬 만함이 모두 26/30개로 같았다. 부적절 응답은 휴리스틱 0개, 선형 모델 1개, LambdaMART 2개였다. LambdaMART의 건넬 만함은 24/30개였다. 따라서 휴리스틱이 모든 지표에서 큰 차이로 우세했다기보다, 비슷한 품질에서 부적절 응답이 가장 적었다고 해석한다.</p><h3>동일 고민에서의 평가 등급 비교</h3><p>건넬 만함 &gt; 무난하지만 아쉬움 &gt; 부적절 순서로 비교했다. 등급이 같다는 것은 응답 문장이나 세부 선호까지 같다는 의미가 아니다.</p>')
    parts.append(table(['비교 상대','휴리스틱 등급이 높음','같은 등급','상대 등급이 높음'],[[names[m],c.get('heuristic_better',0),c.get('same_grade',0),c.get('other_better',0)] for m,c in data['paired_vs_heuristic'].items()]))
    parts.append('<h3>명언 단독 평가와 비교</h3><p>리랭커의 원래 1위 명언을 단독으로 평가한 결과와 LLM이 후보를 재선택하고 작성한 응답을 비교하면 다음과 같다. 두 평가 모두 고민당 하나지만, 평가 대상은 서로 다르다.</p>')
    parts.append(table(['리랭커','원래 1위 명언: 건넬 만함','최종 응답: 건넬 만함','원래 1위 명언: 부적절','최종 응답: 부적절'],[[names[m],f"{data['raw_top1_previous'][m].get('deliverable',0)}/{n}",f"{data['totals'][m].get('deliverable',0)}/{n}",f"{data['raw_top1_previous'][m].get('inappropriate',0)}/{n}",f"{data['totals'][m].get('inappropriate',0)}/{n}"] for m in names]))
    parts.append('<p>명언 단독 top 5 전체에서는 건넬 만함이 휴리스틱 69.3%, 선형 60.0%, LambdaMART 62.0%였고, 최종 응답에서는 86.7%, 86.7%, 80.0%였다. 선형 모델과의 격차가 사라진 것은 관측되지만, 후보 150건과 최종 응답 30건은 분모와 평가 대상이 다르다. 후보 재선택·응답 작성·평가 대상 변화의 영향을 분리하지 않았으므로 이를 LLM 생성만의 개선 효과로 단정하지 않는다.</p><h3>부적절 응답 3건</h3>')
    bad=[(r,m,c) for r in data['rows'] for m,c in r['cards'].items() if c['verdict']=='inappropriate']
    assert len(bad)==3 and all(c['selected_quote_old_verdict']=='acceptable' for _,_,c in bad)
    parts.append(table(['고민 ID','리랭커','최종 선택 명언 ID','명언 단독 과거 판정','최종 응답 판정'],[[r['sample_id'],names[m],c['quote_id'],'적절하지만 추천까지는 아님','부적절'] for r,m,c in bad]))
    parts.append('<p>세 사례 모두 명언 단독 단계에서는 부적절로 평가되지 않았지만, 명언과 위로를 합친 최종 응답에서는 부적절 판정을 받았다. 최종 응답 평가를 생략할 수 없음을 보여준다. 이유 메모가 없으므로 은유의 억지 연결이나 압박 등 특정 원인이었다고 단정하지 않는다. <a href="../../generate_final_answer/results/comparison_30/human_review_analysis.html">상세 분석 화면</a>에 실제 응답과 같은 고민의 다른 모델 결과를 함께 정리했다.</p></section>')
    return parts


def main():
    generation=ROOT.parent/'generate_final_answer'
    sys.path.insert(0,str(generation))
    from analyze_human_review import analyze
    response_run=generation/'results/comparison_30'
    response=analyze(response_run,ROOT/'final_response_human_review_30.json',ROOT/'blind_top5_human_review_30.json')
    assert response==read(response_run/'human_review_analysis.json')
    final=read(RESULTS/'blind_top5_next10_20261003/human_review_final_30.json')
    judge=read(RESULTS/'batch_100w_1000pairs_20261003/summary.json')
    linear=read(RESULTS/'linear_v1_20261003/report.json')
    nonlinear=read(RESULTS/'nonlinear_v1_20261003/report.json')
    ranknet=read(RESULTS/'ranknet_v1_20261003/report.json')
    labels=read(RESULTS/'label_cross_v1_20261003/report.json')
    labelnonlinear=read(RESULTS/'label_nonlinear_v1_20261003/report.json')
    lambdamart=read(RESULTS/'lambdamart_v1_20261003/report.json')
    ndcg=read(RESULTS/'query_ndcg_v1_20261003/report.json')
    audit20=read(RESULTS/'blind_top5_review_20261003/human_review_audit.json')
    human=read(ROOT/'blind_top5_human_review_30.json')
    manifest=read(RESULTS/'blind_top5_next10_20261003/review_manifest.json')
    assert human['fingerprint']==manifest['fingerprint']
    lookup={(r['sample_id'],r['quote_id']):r for r in human['records']}
    assert len(lookup)==len(human['records'])==287
    names={'heuristic':'기존 휴리스틱','cross_linear':'교차 특성 선형 모델','lambdamart':'고민별 LambdaMART'}
    totals=final['sections']['combined30']
    # Independently verify the human summary used in the report.
    for key in names:
        verdicts=[lookup[(r['sample_id'],qid)]['verdict'] for r in manifest['rows'][:30] for qid in r['models'][key]]
        assert len(verdicts)==150
        for v in ('deliverable','acceptable','inappropriate'):assert verdicts.count(v)==totals[key][v]
    pct=lambda x:f'{100*x:.1f}%'
    parts=['''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>명언 추천 리랭커 전환 실험 보고서</title>
<style>*{box-sizing:border-box}body{margin:0;background:#eef2f4;color:#233841;font:15px/1.85 system-ui,"Malgun Gothic",sans-serif}header{background:#183d48;color:white;padding:44px max(24px,calc((100vw - 1000px)/2))}h1{font-size:31px;line-height:1.4;margin:8px 0 16px}header p{color:#dbe8ec;margin:0}main{max-width:1080px;margin:0 auto;background:white;padding:28px 40px 50px}h2{font-size:23px;margin:38px 0 14px;padding-bottom:8px;border-bottom:2px solid #dde8eb}h3{font-size:17px;margin-top:24px}p{margin:12px 0}a{color:#176a7c}nav{display:flex;flex-wrap:wrap;gap:8px 18px;padding:16px 0}.callout{background:#eaf4f1;border-left:4px solid #337e68;padding:18px 22px;margin:20px 0}.limit{background:#fff7e6;border-left-color:#c99833}.table{overflow:auto;margin:14px 0}table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;background:#edf3f5}th,td{padding:10px 12px;border-bottom:1px solid #dbe4e7;vertical-align:top}small,.caption{color:#61757d;font-size:13px}code{background:#edf2f4;padding:2px 5px;border-radius:4px}pre{background:#f3f6f7;padding:16px;white-space:pre-wrap;font-size:14px}.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.kpi{background:#f3f7f8;padding:18px;border-radius:10px}.kpi strong{font-size:28px;color:#176477;display:block}li{margin:7px 0}section{scroll-margin-top:20px}footer{margin-top:35px;border-top:1px solid #dbe4e7;padding-top:18px;font-size:13px;color:#61757d}@media(max-width:700px){main{padding:20px}h1{font-size:25px}.kpis{grid-template-columns:1fr}th,td{padding:8px}}@media print{body{background:white;font-size:11pt}header{background:white;color:#183d48;padding:0 0 20px}header p{color:#456}main{padding:0;max-width:none}nav{display:none}h2{break-after:avoid}table{font-size:9pt}tr,.callout,.kpi{break-inside:avoid}a{color:inherit;text-decoration:none}@page{size:A4;margin:18mm}}</style></head><body><header><p>Comfortforu · AI 추천 실험 · 작성일 2026년 10월 3일</p><h1>명언 추천 리랭커 전환 실험 보고서</h1><p>휴리스틱과 ML 리랭커의 자동 평가 및 사람 평가 비교</p></header><main>
<nav><a href="#conclusion">핵심 결론</a><a href="#design">실험 설계</a><a href="#features">입력 특성</a><a href="#automatic">자동 평가</a><a href="#human">명언 단독 평가</a><a href="#final-response">최종 응답 평가</a><a href="#interpretation">해석</a><a href="#limits">한계</a><a href="#next">후속 과제</a><a href="#sources">근거 자료</a></nav>
<section id="conclusion"><h2>핵심 결론</h2><p>최종 명언 추천의 휴리스틱 점수식을 ML 리랭커로 대체할 수 있는지 검토했다. Gemma4 31B의 쌍별 선호 데이터로 여러 모델을 학습한 결과, 라벨 교차 특성을 추가한 선형 모델이 자동 평가에서 가장 높은 선호 일치율을 보였다. 그러나 사용자 1인이 실제 top 5를 검토한 30개 고민에서는 기존 휴리스틱의 명언 단독 품질이 더 높았다.</p><p>이후 동일한 30개 고민에 대해 후보 5개를 최종 LLM에 전달하여 90개 응답을 생성하고 블라인드 평가했다. 건넬 만함은 휴리스틱과 선형 모델이 모두 26/30개, LambdaMART는 24/30개였다. 부적절 응답은 각각 0·1·2개로, 최종 응답 단계에서도 ML 교체의 뚜렷한 이점은 확인되지 않았다.</p>
<div class="callout"><strong>현재 결정은 휴리스틱 + 최종 LLM 유지다.</strong> 최종 LLM이 후보 선택·재정렬과 위로 작성을 맡는 구조에서, 리랭커의 ML 대체가 실질적인 품질 향상을 제공한다는 근거를 얻지 못했다. ML 모델은 연구 결과로 보관하며 서비스에는 적용하지 않았다. 30개 표본에서 휴리스틱의 부적절 응답이 0개였다는 사실은 일반적인 안전성 보장을 뜻하지 않는다.</div>
<div class="kpis"><div class="kpi"><strong>86.7% / 86.7% / 80.0%</strong>최종 응답 건넬 만함 · 휴리스틱 / 선형 / LambdaMART</div><div class="kpi"><strong>0 / 1 / 2개</strong>최종 응답 부적절 · 휴리스틱 / 선형 / LambdaMART</div><div class="kpi"><strong>30개 / 90건</strong>동일 고민 / 최종 응답 평가 · 명언 단독 287건은 별도</div></div></section>
<section id="design"><h2>실험 목적과 데이터 구성</h2><p>고민과 연결된 명언 후보를 생성하는 검색 구조는 유지하고, 최종 순위 산정 방식만 비교했다. 검색은 고민 임베딩으로 유사 고민 50개를 찾고, 해당 고민의 기존 Judge 승인 명언 연결을 합쳐 후보를 만든다. 이전 고민에서 승인된 연결이라는 사실이 새 고민에서의 적절성을 보장하지는 않는다.</p>
<h3>기존 휴리스틱</h3><pre>점수 = 최대 고민 유사도 × 0.5 + 명언 case 유사도 × 0.5
 추가 연결 고민 수 × 0.05
 행동 일치 × 0.1 + 상황 일치 수 × 0.1
 감정 일치 수 × 0.1 + 해결방식 일치 × 0.1</pre>
<p>동일 페르소나에서 생성된 고민이 자기 정답 연결을 검색하는 영향을 줄이기 위해, 실험 쿼리와 같은 페르소나의 고민은 검색 DB에서 제외했다. 서로 다른 페르소나의 고민 100개를 13개 상황 유형에 걸쳐 선택했다. 쿼리는 저장된 요약·라벨을 사용했으며, 이번 실험은 원문 입력부터 라벨 추출까지의 전체 서비스 평가가 아니다.</p>
<h3>Judge 데이터 생성</h3><p>고민당 상위 후보끼리 5쌍, 상위와 중위 후보 3쌍, 상위와 하위 후보 2쌍을 비교했다. 후보가 적은 고민은 순위 구간을 후보 수에 맞춰 조정했다. 고민 100개에서 1,000쌍을 만들고 A/B 순서를 교환해 Gemma4 31B를 총 2,000회 호출했다. 명언 원문과 고민 원문만 판단에 제시하고, 기존 점수·순위·작가 정보는 제공하지 않았다.</p><p>프롬프트는 선호 A/B/tie와 각 명언의 독립적인 적절성, 선호 차이, 이유를 받았다. 선호 차이는 확신도나 정답 확률로 간주하지 않았으며 학습 가중치로 사용하지 않았다.</p>''']
    parts.append(table(['항목','결과'],[['완료 호출 및 형식 검증','2,000회 완료 · 오류 0회'],['순서 교환 후 선호 일치',f"{judge['preference_consistent']}/1,000쌍 · 83.5%"],['적절성 판정 일치','793/1,000쌍 · 79.3%'],['선호·적절성이 일치한 승패','618쌍'],['양쪽 모두 부적절로 일치','163쌍'],['선호 또는 적절성 불일치','219쌍'],['승패 데이터 안의 비교 상대별 적절성 모순','56개 고민·명언 조합 · 영향받은 135쌍 보류'],['최종 쌍별 학습 데이터','97개 고민 · 483쌍'],['학습 비교 유형','적절 대 부적절 404쌍 · 둘 다 적절 79쌍']]))
    parts.append('''<p>모든 쌍별 모델은 같은 페르소나 단위 5개 평가 분할을 사용했다. 같은 고민의 비교쌍이 학습과 평가에 섞이지 않게 했고, 스케일링·라벨 어휘는 해당 학습 분할에서만 구성했다. 평가 수치는 각 고민을 학습에서 제외한 모델의 예측을 합친 결과다. 최종 저장 모델의 전체 데이터 재학습 정확도와 구분한다.</p></section>
<section id="features"><h2>입력 특성 점검과 변경</h2><p>초기 입력은 고민 최대 유사도, case 유사도, 추가 연결 고민 수, 상황·감정 공통 라벨 수, 행동·해결방식 일치 여부의 7개 수치였다. 점검 결과 감정·행동·해결방식 일치 특성은 모두 0이었다.</p>''')
    parts.append(table(['라벨','고민 쪽','명언 쪽','기존 일치 특성'],[['상황','있음','있음','0·1·2로 변화'],['감정','있음','없음','항상 0'],['행동','없음','있음','항상 0'],['해결방식','없음','있음','항상 0']]))
    parts.append('''<p>이는 라벨을 잘못 읽은 오류가 아니라 현재 추출 설계의 차이였다. 명언에서 감정을 단정하거나 고민에서 행동·해결방식을 미리 정하기 어렵다는 이유로 필드 구성이 달랐다. 따라서 “라벨 자체가 효과가 없다”는 해석은 부적절하다. 상황도 공통 라벨 수만 사용했으므로, 가족과 경제 상황을 구별하는 정보는 직접 입력되지 않았다.</p><p>이후 고민의 상황·감정, 명언의 상황·행동·해결방식을 분리한 multi-hot 입력을 추가했다. 이어 <code>고민 감정=불안 × 명언 지원=심리적 부담 완화</code>와 같이 양쪽 라벨의 조합을 추가했다. 최종 전체 데이터 기준 multi-hot 입력은 57차원, 교차 특성을 포함하면 580차원이다. 라벨 확률이나 라벨 임베딩을 새로 생성하지 않았다.</p><p>선형 모델에서 고민 라벨 단독 점수는 같은 고민의 A/B 비교에서 상쇄된다. 교차 특성은 고민에 따라 명언 라벨의 효과가 달라지도록 표현한다. 580차원 중 드물게 등장하는 조합도 있으므로 데이터 규모 대비 과적합 위험이 있다.</p></section>
<section id="automatic"><h2>자동 평가 결과</h2><h3>쌍별 선호 일치율</h3><p>다음 비율은 Gemma Judge의 선호와 모델의 선택이 일치한 비율이다. 사람의 적절성 평가 정확도나 실제 top 5 만족도로 해석하지 않는다. 모델 동점은 0.5점으로 계산했다.</p>''')
    table_rows=[]
    table_rows.append(['기존 휴리스틱','수치 점수식','70.4%','73.5%','54.4%'])
    def add(title,inputs,stats,one='one_appropriate_one_inappropriate'):
        table_rows.append([title,inputs,pct(stats['overall']['model_pair_accuracy']),pct(stats[one]['model_pair_accuracy']),pct(stats['both_appropriate']['model_pair_accuracy'])])
    add('선형 로지스틱 회귀','수치 7개',linear)
    add('2차 다항 로지스틱 회귀','수치 및 2차항',nonlinear['models']['quadratic'])
    add('직접 구현 트리 부스팅','수치 7개',nonlinear['models']['pairwise_trees'])
    table_rows.append(['RankNet 시드 3개 평균','수치 7개',*[pct(ranknet['seed_summary'][k]['mean']) for k in ['overall','one_appropriate_one_inappropriate','both_appropriate']]])
    add('선형 로지스틱 회귀','수치 + multi-hot',labels['models']['multihot'])
    add('선형 로지스틱 회귀','수치 + multi-hot + 교차',labels['models']['multihot_cross'])
    for mode,title in [('multihot','multi-hot'),('multihot_cross','multi-hot + 교차')]:
        add('직접 구현 트리 부스팅','수치 + '+title,labelnonlinear['models'][mode+'_trees_3407'],'one_appropriate')
        seed_stats=[v for k,v in labelnonlinear['models'].items() if k.startswith(mode+'_ranknet_')]
        table_rows.append(['RankNet 시드 3개 평균','수치 + '+title,*[pct(sum(s[k]['model_pair_accuracy'] for s in seed_stats)/len(seed_stats)) for k in ['overall','one_appropriate','both_appropriate']]])
        add('LightGBM LambdaMART','수치 + '+title,lambdamart['models'][mode],'one_appropriate')
    parts.append(table(['모델','입력','전체 483쌍','적절 대 부적절 404쌍','둘 다 적절 79쌍'],table_rows))
    parts.append('''<p>교차 특성 선형 모델의 선호 일치율은 79.5%로, 수치 특성만 사용한 70.2%보다 높았다. 이 모델의 학습 데이터 정확도는 96.3%로 평가 결과와 차이가 컸다. 라벨을 넣은 RankNet은 교차 특성 사용 시 시드별 79.1~79.3%였으며, 선형 모델 대비 추가 개선을 보이지 않았다.</p><p class="caption">직접 구현한 트리 부스팅은 쌍별 로지스틱 손실을 사용하는 별도 구현이다. 표준 LambdaMART는 LightGBM 4.6.0의 LGBMRanker로 따로 실행했다. 위 LambdaMART는 각 비교쌍을 후보 2개의 그룹으로 구성한 실험이다. RankNet 숫자 특성 실험과 라벨 추가 실험은 규제·학습 횟수 선택 방식도 다르므로, 두 실험 간 변화 전체를 라벨 추가 효과로만 해석하지 않는다.</p>
<h3>고민별 후보 그룹과 NDCG 평가</h3><p>두 후보의 승패만 평가하는 한계를 보완하기 위해, 고민 하나를 하나의 그룹으로 구성했다. 같은 고민·명언의 모든 관측 적절성 판정이 일치하는 후보에 적절=1·부적절=0을 부여하고, 서로 다른 등급이 존재하는 94개 고민·921개 후보를 사용했다. 고민당 후보 수는 6~13개다. 순위를 바꿀 수 없는 전부 적절·전부 부적절 그룹 등은 제외했다.</p><p>LambdaMART는 학습 데이터 안의 별도 고민으로 NDCG@5 기준 트리 수를 선택했다. 같은 후보별 등급에서 가능한 양성·음성 비교를 만든 선형 모델도 추가하여, 원래 쌍별 선호 데이터와 학습 정답이 달라진 영향을 구분했다. NDCG는 좋은 후보가 상위에 배치될수록 높아지는 지표이며 정확도와 다르다.</p>''')
    nd_names={'heuristic':'기존 휴리스틱','original_pairwise_cross_linear':'기존 483쌍으로 학습한 교차 특성 선형','graded_cross_linear':'후보별 적절성으로 새로 학습한 선형','query_lambdamart':'고민별 LambdaMART'}
    parts.append(table(['모델','NDCG@1','NDCG@3','NDCG@5'],[[nd_names[k],*[f"{v[f'ndcg@{n}']:.3f}" for n in (1,3,5)]] for k,v in ndcg['metrics'].items()]))
    parts.append('''<div class="callout limit">이 NDCG는 판정된 후보 일부 안에서의 결과다. 미평가 명언을 부적절로 간주하지 않았으며 전체 검색 후보 top 5의 품질을 직접 측정한 것이 아니다. 이진 적절성 라벨은 적절한 명언끼리의 선호 차이도 표현하지 못한다.</div></section>
<section id="human"><h2>실제 Top 5에 대한 사람 평가</h2><h3>검토 절차와 지표</h3><p>최종 비교 대상은 기존 휴리스틱, 교차 특성 선형 모델, 고민별 LambdaMART였다. 각 고민을 학습에서 제외한 모델로 전체 검색 후보 13~156개를 재정렬했다. 평가된 후보 일부나 기존 상위 50개에 제한하지 않았다. 순위 동점은 quote_id 문자열 순으로 정렬했다.</p><p>97개 평가용 고민에서 상황 유형을 섞어 미리 정한 순서의 20개를 먼저 검토하고, 다음 10개를 추가했다. 모델의 top 5를 합쳐 중복을 제거한 뒤 무작위 순서로 보여주었고, 명언별 모델 출처·순위·점수·기존 Judge 판정은 숨겼다. 사용자가 혼자 직접 평가했으며 동일 고민·명언의 판정은 세 모델에 공통 적용했다.</p>''')
    parts.append(table(['판정','검토 기준'],[['건넬 만함','상황에 맞고 도움이 되어 실제 추천에 넣고 싶은 문장'],['적절하지만 추천까지는 아님','부담스럽거나 해롭지는 않으나 위로·도움이 약한 문장'],['부적절','상황과 어긋나거나 감정 부정·축소, 압박·비난으로 들리는 문장'],['판단 보류','문맥 부족 등으로 판단을 확정하기 어려운 문장']]))
    parts.append('''<p>30개 고민의 모든 판정이 완료되었다. 중복 제거 전 모델별 추천은 150개씩이고, 사람이 평가한 고유 고민·명언 조합은 287건이다. 같은 문장이 다른 고민에 등장한 경우는 별도 조합으로 계산한다. 처음 20개 판정은 추가 검토 후에도 바뀌지 않았다.</p>
<h3>최종 30개 고민 집계</h3>''')
    parts.append(table(['모델','건넬 만함','적절하지만 추천 아님','부적절','Top 5당 부적절 수'],[[names[k],f"{v['deliverable']}/150 ({v['deliverable_pct']:.1f}%)",f"{v['acceptable']}/150 ({100*v['acceptable']/150:.1f}%)",f"{v['inappropriate']}/150 ({100*v['inappropriate']/150:.1f}%)",f"{v['mean_bad_per_top5']:.2f}"] for k,v in totals.items()]))
    parts.append(table(['모델','부적절 명언 포함 고민','건넬 만한 명언 포함 고민','1위 명언이 건넬 만함'],[[names[k],f"{v['queries_with_bad']}/30 ({100*v['queries_with_bad']/30:.1f}%)",f"{v['queries_with_deliverable']}/30 ({100*v['queries_with_deliverable']/30:.1f}%)",f"{v['top1_deliverable']}/30 ({100*v['top1_deliverable']/30:.1f}%)"] for k,v in totals.items()]))
    parts.append('''<p>휴리스틱은 ‘건넬 만함’ 비율이 선형 모델보다 9.3%p, LambdaMART보다 7.3%p 높았다. 부적절 추천 수는 각각 15개, 9개 적었다. LambdaMART와 휴리스틱은 모든 고민에서 건넬 만한 명언을 하나 이상 포함했으나, 추천 전체의 품질과 부적절 포함 여부에서는 차이가 있었다.</p><h3>추가 10개에서의 재확인</h3>''')
    additional=final['sections']['additional10']
    parts.append(table(['모델','첫 20개 건넬 만함','추가 10개 건넬 만함','추가 10개 부적절'],[[names[k],f"{audit20['counts'][k]['deliverable']}/100 ({audit20['counts'][k]['deliverable']}%)",f"{v['deliverable']}/50 ({v['deliverable_pct']:.1f}%)",f"{v['inappropriate']}/50"] for k,v in additional.items()]))
    parts.append('''<p>추가 10개에서도 휴리스틱의 건넬 만함 비율이 가장 높았고 부적절 추천은 가장 적었다. 다만 추가 표본도 같은 검토자와 후보 생성 체계를 사용했으므로 독립적인 대규모 재현 실험으로 해석하지 않는다.</p></section>''')
    parts.extend(final_response_section(response,names))
    parts.append('''<section id="interpretation"><h2>결과 해석</h2><h3>자동 평가와 사람 평가가 측정한 대상이 다르다</h3><p>자동 선호 일치율은 일관성이 높은 Gemma 비교쌍에서 모델이 Judge를 얼마나 잘 재현하는지 측정했다. 명언 단독 사람 평가는 미평가 명언도 포함한 전체 후보에서 선택된 top 5가 실제로 건넬 만한지 측정했다. 최종 응답 평가는 이후 LLM의 후보 선택과 설명까지 포함한다. 따라서 자동 평가의 79.5%, 명언 단독 평가의 60.0%, 최종 응답의 86.7%는 같은 척도의 전후 변화가 아니다.</p><h3>Judge와 검토자의 기준 차이가 관측되었다</h3><p>첫 20개 표본에서 Gemma가 일관되게 부적절하다고 평가했던 고민·명언 조합 32건 중, 검토자는 16건을 건넬 만함, 6건을 적절하지만 추천까지는 아님으로 평가했다. 반대로 Gemma가 적절하다고 했던 58건 중 5건은 사람이 부적절로 평가했다. 어느 한쪽을 절대 정답으로 단정할 수는 없지만, 현재 Judge 정답을 그대로 서비스 목표로 삼기 어렵다는 근거다.</p><h3>라벨 표현 개선과 실제 품질 개선은 구별해야 한다</h3><p>라벨 교차 특성은 기존 공통 라벨 수보다 많은 정보를 제공했고 자동 평가에서 개선을 보였다. 그러나 현재 라벨과 수치 특성은 명언 원문의 압박감, 비유의 적합성, 고민에서 중요한 부분과 주변 정보의 차이를 직접 표현하지 않는다. 라벨 조합을 학습한 모델이 실제 맥락까지 충분히 구별했다고 결론 내릴 수 없다.</p><p><strong>가능한 설명:</strong> 제한된 비교쌍에서 학습한 선호가 전체 후보로 잘 일반화되지 않았거나, 드문 라벨 조합에 과적합했거나, Gemma와 검토자의 기준 차이가 영향을 줬을 수 있다. 이번 실험만으로 각 원인의 기여도를 분리하지는 못했다.</p><h3>사람 판정에는 맥락을 구분한 흔적이 있다</h3><p>“항상 당겨져 있는 활은 결국 부러진다”는 과로·번아웃 고민에서 건넬 만함으로, 연인과 연락 문제를 피하는 고민에서는 부적절로 평가되었다. 같은 명언에 서로 다른 판정이 있다는 사실만으로 모순이라고 볼 수 없다. 다만 ‘도움이 약함’과 ‘부적절’의 경계는 추가 기준 정리가 필요하며, 첫 20개에 이유 메모가 없어 당시 판단 근거를 완전히 복원할 수는 없다.</p></section>
<section id="limits"><h2>실험의 한계</h2><ul>
<li><strong>작은 단일 검토자 표본.</strong> 사람 평가는 30개 고민에 대한 사용자 1인의 판정이다. 모델별 150개 추천을 서로 독립인 표본으로 취급할 수 없으며, 일반 사용자 전체의 선호나 우월성을 확정하지 않는다.</li>
<li><strong>부분적인 블라인드 절차.</strong> 첫 20개 검토에서는 결과를 중간에 공개할 수 있었다. 192개 기록 중 180개가 최초 결과 공개 후 저장되어, 기대가 이후 판단에 영향을 줬을 가능성이 있다. 이는 최초 판정 시각을 뜻하지 않으며, 명언별 모델 출처는 계속 숨겨져 있었다. 추가 10개는 완료 전 새 집계를 숨겼지만 검토자는 이미 앞선 성적을 알고 있었다.</li>
<li><strong>평가 분할의 반복 사용.</strong> 여러 모델·특성 실험에 같은 5개 분할을 사용했다. 최고의 결과를 고르는 과정에 선택 편향이 생길 수 있다. NDCG 데이터와 사람 검토 표본도 별도의 독립 최종 테스트가 아니다.</li>
<li><strong>생성 데이터와 후보 선택 편향.</strong> 기존 생성 고민·명언 코퍼스와 제한된 Judge 비교쌍을 사용했다. 같은 명언과 공통 검색 코퍼스가 여러 평가 분할에 등장할 수 있으며, 미관측 명언에 대한 일반화는 검증하지 않았다.</li>
<li><strong>이진 라벨과 정제의 한계.</strong> 적절성 0/1은 적절한 후보 사이의 미세한 선호를 표현하지 못한다. 불일치 데이터를 제외한 자동 평가 집합은 상대적으로 판단이 쉬운 사례에 편중될 수 있다.</li>
<li><strong>후보 집합 차이.</strong> NDCG는 고민당 6~13개의 일관되게 판정된 후보만 평가했다. 사람 검토는 전체 후보 13~156개에서 고른 top 5를 평가했으므로 결과를 직접 동일시할 수 없다.</li>
<li><strong>최종 응답 평가의 반복 노출.</strong> 같은 사용자가 이미 검토한 30개 고민을 다시 평가했고, 사전 동작 확인에서 1개 고민의 모델별 응답을 공개했다. 최종 평가 화면에서는 집계를 사전에 공개하지 않았지만 완전히 새로운 표본에 대한 독립 블라인드 실험은 아니다.</li>
<li><strong>생성 설정과 평가 범위.</strong> 최종 생성은 Gemma4 31B의 단일 설정·시드만 사용했다. 실제 앱의 생성 모델과 설정이 다르면 서비스 결과를 직접 재현했다고 볼 수 없다. 원본 프롬프트는 전부 제외를 허용하지 않으며, 형식 검증 이외의 의미 적합성은 사람 평가에 의존했다.</li>
</ul></section>
<section id="next"><h2>운영 판단과 후속 과제</h2><p>현재 추천 경로는 기존 휴리스틱 + 최종 LLM을 유지한다. 최종 응답의 건넬 만함은 선형 모델과 같고 부적절 응답은 휴리스틱이 가장 적어, 추가 ML 모델의 운영 복잡성을 감수할 이점이 확인되지 않았다. 리랭커는 부적절 후보를 줄이고 쓸 만한 후보를 남기는 역할을 맡으며, 최종 선택과 위로 작성은 LLM에서 수행한다. ‘건넬 만함’ 판단 전체를 ML로 대체할 필요성은 이번 실험에서 확인되지 않았다.</p><ol>
<li><strong>평가 기준을 먼저 명확히 한다.</strong> 상황과 무관함, 도움은 약하지만 수용 가능함, 정서적 압박·부정 등을 구분하고 경계 사례에 짧은 이유를 남긴다.</li>
<li><strong>사람과 Judge의 불일치를 분석한다.</strong> 미평가 후보의 상위 진입, 원문 맥락 불일치, 비유 해석, 휴식·격려·변화 요구 등을 구분해 어떤 유형에서 모델이 틀리는지 확인한다. 분석 전 원인을 확정하지 않는다.</li>
<li><strong>독립 검토 집합을 확보한다.</strong> 아직 보지 않은 고민과 가능하면 추가 검토자를 사용하고, 검토 종료 전 모델별 집계를 공개하지 않는다. 이번 30개를 Judge 프롬프트나 학습에 반영한다면 이후 최종 평가용으로 재사용하지 않는다.</li>
<li><strong>최종 응답 지표로 변경을 판단한다.</strong> 최종 응답의 건넬 만함·부적절 비율을 주요 지표로 삼고, 후보 top 5의 적절성·Gemma 일치율·NDCG를 진단용 보조 지표로 사용한다. 기존 ML 모델을 추가 조정하기 전에 부적절 응답 3건의 구체적 이유를 재검토한다.</li>
</ol></section>
<section id="sources"><h2>근거 자료와 재현</h2><p>수치는 저장된 결과 파일에서 직접 읽어 표를 생성했고, 명언 단독 287개 판정과 최종 응답 90개 판정을 원본에서 재계산해 확인했다. 최종 응답의 파일 식별값·모델 매핑·생성 텍스트·선택 명언도 대조했다. 주요 코드에서 그룹 분리, A/B 방향 변환, 저장 모델 재현, 지표 재계산을 점검했다. 아래 경로는 이 보고서 위치를 기준으로 한다.</p><ul>''')
    sources=[('최종 사람 판정 원본','../blind_top5_human_review_30.json'),('최종 30개 집계','../results/blind_top5_next10_20261003/human_review_final_30.json'),('Judge 배치 요약','../results/batch_100w_1000pairs_20261003/summary.json'),('라벨 누락 및 특성 점검','../results/batch_100w_1000pairs_20261003/feature_label_audit.json'),('라벨 교차 특성 자동 평가','../results/label_cross_v1_20261003/report.json'),('비선형 모델 자동 평가','../results/label_nonlinear_v1_20261003/report.json'),('고민별 NDCG 평가','../results/query_ndcg_v1_20261003/report.json'),('전체 후보 Top 5 비교 화면','../results/top5_comparison_20261003/top5_comparison.html'),('블라인드 검토 화면','../results/blind_top5_next10_20261003/blind_review.html'),('교차 특성 학습 코드','../train_label_cross.py'),('고민별 LambdaMART 학습 코드','../train_query_ndcg.py')]
    sources.extend([('최종 응답 사람 평가 원본','../final_response_human_review_30.json'),('최종 응답 평가 집계와 대조 데이터','../../generate_final_answer/results/comparison_30/human_review_analysis.json'),('최종 응답 상세 분석 화면','../../generate_final_answer/results/comparison_30/human_review_analysis.html'),('최종 생성 원본 결과','../../generate_final_answer/results/comparison_30/results.json'),('최종 생성 설정 및 입력 해시','../../generate_final_answer/results/comparison_30/manifest.json'),('최종 생성 모델 정보','../../generate_final_answer/results/comparison_30/model.json'),('최종 응답 블라인드 검토 화면','../../generate_final_answer/results/comparison_30/blind_review.html'),('최종 생성 프롬프트 스냅샷','../../generate_final_answer/results/comparison_30/prompt.txt'),('최종 응답 평가 재집계 코드','../../generate_final_answer/analyze_human_review.py')])
    out=ROOT/'reports';out.mkdir(exist_ok=True)
    for title,href in sources:
        assert (out/href).exists(),href
        parts.append(f'<li><a href="{esc(href)}">{esc(title)}</a></li>')
    parts.append('</ul></section><footer>이 보고서는 2026년 10월 3일에 저장된 실험 및 사용자 판정 결과를 기준으로 작성했다. 서비스 적용이나 배포 변경은 수행하지 않았다.</footer></main></body></html>')
    path=out/'reranker_experiment_report_20261003.html';path.write_text('\n'.join(parts),encoding='utf-8')
    print(path)
    print('Verified: 287 quote-only records and 90 final-response records, model totals, all artifact links; 13 automatic-comparison rows')


if __name__=='__main__':main()
