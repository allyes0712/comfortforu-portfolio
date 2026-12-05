"""Audit final-response human ratings and join them to earlier quote-only ratings."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path

from run_comparison import read, write, MODELS

ROOT = Path(__file__).resolve().parent
GRADES = {'inappropriate': 0, 'acceptable': 1, 'deliverable': 2}
NAMES = {'inappropriate': '부적절', 'acceptable': '무난하지만 아쉬움', 'deliverable': '건넬 만함'}


def analyze(source, review, quote_review):
    manifest, human = read(source / 'blind_manifest.json'), read(review)
    assert human['schema'] == 'final_response_review_v1'
    assert human['fingerprint'] == manifest['fingerprint'], 'Wrong review source'
    records = {r['card_id']: r for r in human['records']}
    assert len(records) == len(human['records']) == len(manifest['mapping']), 'Missing or duplicate records'
    assert set(records) == set(manifest['mapping'])
    assert all(r['verdict'] in GRADES for r in records.values()), 'Incomplete review'
    results = {r['job_id']: r for r in read(source / 'results.json')}
    jobs = {r['job_id']: r for r in read(source / 'jobs.json')}
    old = read(quote_review)
    assert old['fingerprint'] == read(source / 'manifest.json')['source_hashes']['candidates_sha256']
    previous = {(r['sample_id'], r['quote_id']): r['verdict'] for r in old['records']}
    rows = []
    for row in manifest['rows']:
        cards = {}
        for card in row['cards']:
            mapping = manifest['mapping'][card['id']]
            generated = results[mapping['job_id']]
            q = generated['result']['selected_quotes'][0]
            assert generated['result']['comfort'] == card['comfort'] and q['quote'] == card['quote']
            raw_first = jobs[mapping['job_id']]['candidates'][0]
            cards[mapping['method']] = {
                'verdict': records[card['id']]['verdict'], 'quote_id': q['quote_id'],
                'quote': card['quote'], 'comfort': card['comfort'],
                'selected_quote_old_verdict': previous[(row['sample_id'], q['quote_id'])],
                'raw_top1_old_verdict': previous[(row['sample_id'], raw_first['quote_id'])],
                'issues': records[card['id']]['issues'], 'note': records[card['id']]['note']}
        rows.append({'sample_id': row['sample_id'], 'worry': row['worry'], 'cards': cards})
    totals = {m: dict(Counter(r['cards'][m]['verdict'] for r in rows)) for m in MODELS}
    pairwise = {}
    for other in ('cross_linear', 'lambdamart'):
        pairwise[other] = dict(Counter('heuristic_better' if (delta := GRADES[r['cards']['heuristic']['verdict']] - GRADES[r['cards'][other]['verdict']]) > 0 else 'other_better' if delta < 0 else 'same_grade' for r in rows))
    transitions = {m: dict(Counter(r['cards'][m]['selected_quote_old_verdict'] + ' -> ' + r['cards'][m]['verdict'] for r in rows)) for m in MODELS}
    raw_top1 = {m: dict(Counter(r['cards'][m]['raw_top1_old_verdict'] for r in rows)) for m in MODELS}
    return {'queries': len(rows), 'ratings': len(records), 'fingerprint': manifest['fingerprint'],
            'totals': totals, 'paired_vs_heuristic': pairwise, 'raw_top1_previous': raw_top1,
            'selected_quote_to_final_response': transitions,
            'revealed_at': human.get('revealed_at'),
            'after_reveal_records': sum(bool(r.get('after_results_revealed')) for r in records.values()),
            'notes_count': sum(bool(r.get('note')) for r in records.values()),
            'issues_count': sum(bool(r.get('issues')) for r in records.values()), 'rows': rows}


def report(data, source):
    esc = lambda v: html.escape(str(v))
    parts = ['''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>최종 응답 사람 평가 결과</title><style>
body{font:15px/1.8 system-ui,"Malgun Gothic",sans-serif;background:#f4f6f7;color:#263e46;margin:24px}main{max-width:1400px;margin:auto}section,article{background:white;padding:20px;border:1px solid #dbe5e9;border-radius:12px;margin-bottom:16px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:15px}h1{font-size:27px}h2{font-size:21px}h3{font-size:18px}.comfort{background:#eef6f2;padding:14px;white-space:pre-wrap}.bad{background:#ffede7}.quote{border-left:3px solid #87a9b1;padding-left:12px}.muted{color:#657983;font-size:13px}td,th{padding:12px;border-bottom:1px solid #dce5e8;text-align:left}table{width:100%;border-collapse:collapse}.scroll{overflow:auto}@media(max-width:1000px){.grid{grid-template-columns:1fr}body{margin:12px}}</style><main><h1>최종 응답 블라인드 평가 결과</h1><section><p>동일한 고민 30개에 세 리랭커의 상위 후보 5개씩을 전달하고 Gemma4 31B가 선택·재정렬·위로 생성을 수행했다. 선택된 명언과 응답을 함께 평가했다.</p><p><b>휴리스틱과 선형 모델은 건넬 만함 26/30개로 같았다. 부적절 응답은 휴리스틱 0개, 선형 1개, LambdaMART 2개였다.</b> 이 표본에서는 휴리스틱을 유지할 근거가 있지만 일반적 우월성을 확정할 규모는 아니다.</p><div class="scroll"><table><tr><th>리랭커</th><th>건넬 만함</th><th>무난하지만 아쉬움</th><th>부적절</th></tr>''']
    for m, title in MODELS.items():
        counts = data['totals'][m]
        parts.append('<tr><th>' + title + '</th>' + ''.join(f'<td>{counts.get(k,0)}/30 ({100*counts.get(k,0)/30:.1f}%)</td>' for k in ('deliverable','acceptable','inappropriate')) + '</tr>')
    parts.append('</table></div><h2>같은 고민에서의 등급 비교</h2><p>건넬 만함 &gt; 무난하지만 아쉬움 &gt; 부적절 순서로 비교했다. 같은 등급은 응답 내용이나 선호까지 같다는 뜻은 아니다.</p><table><tr><th>비교 상대</th><th>휴리스틱이 높은 등급</th><th>같은 등급</th><th>상대가 높은 등급</th></tr>')
    for m, c in data['paired_vs_heuristic'].items():
        parts.append(f'<tr><th>{MODELS[m]}</th><td>{c.get("heuristic_better",0)}</td><td>{c.get("same_grade",0)}</td><td>{c.get("other_better",0)}</td></tr>')
    parts.append('''</table><h2>명언 단독 평가와의 관계</h2><p>기존 top 5 전체의 건넬 만함 비율은 휴리스틱 69.3%, 선형 60.0%, LambdaMART 62.0%였다. 이번 최종 응답은 각각 86.7%, 86.7%, 80.0%다. 다만 후보 5개 각각을 평가한 지표와 선택·생성된 응답 1개를 평가한 지표는 대상과 분모가 다르므로 이를 그대로 성능 향상 폭으로 읽으면 안 된다.</p><p>같은 30개 고민의 리랭커 원래 1위 명언만 보면 건넬 만함이 휴리스틱 23개, 선형 19개, LambdaMART 22개였다. 최종 응답은 26·26·24개다. 여기에는 LLM의 후보 재선택과 위로 작성, 평가 대상 변화가 함께 포함되므로 생성 자체의 효과만 분리한 실험은 아니다.</p><h2>검토 기록</h2>''')
    parts.append(f'<p>평가 {data["ratings"]}개 모두 완료. 결과 공개 시각은 {esc(data["revealed_at"])}이며 공개 후 기록은 {data["after_reveal_records"]}개다. 이유 메모 {data["notes_count"]}개, 문제 유형 표시 {data["issues_count"]}개다. 기록상 이번 화면의 모델별 집계를 공개하기 전에 평가했다.</p>')
    parts.append('<p class="muted">한 검토자가 이전에도 본 고민을 반복 평가했다. 앞서 1개 고민의 생성 결과는 모델명을 공개한 상태로 제시했다. 모델 선택과 단일 생성 시드에도 결과가 의존한다. 메모가 없으므로 아래 응답을 부적절하다고 평가한 구체적인 이유를 추정해 단정하지 않는다.</p></section><h2>평가 등급이 갈린 고민</h2><p>부적절 응답이 있는 고민을 먼저 배치했다. 각 카드의 과거 평가는 최종 선택된 명언을 단독으로 검토했을 때의 판정이다.</p>')
    differing = [r for r in data['rows'] if len({c['verdict'] for c in r['cards'].values()}) > 1]
    differing.sort(key=lambda r: not any(c['verdict']=='inappropriate' for c in r['cards'].values()))
    for row in differing:
        parts.append(f'<section><h2>{esc(row["sample_id"])}</h2><p>{esc(row["worry"])}</p></section><div class="grid">')
        for m, c in row['cards'].items():
            parts.append(f'<article class="{"bad" if c["verdict"]=="inappropriate" else ""}"><h3>{MODELS[m]} · {NAMES[c["verdict"]]}</h3><p class="quote">{esc(c["quote"])}</p><p class="comfort">{esc(c["comfort"])}</p><p class="muted">명언 {esc(c["quote_id"])} · 명언 단독 과거 판정: {NAMES[c["selected_quote_old_verdict"]]}</p></article>')
        parts.append('</div>')
    parts.append('</main></html>')
    (source / 'human_review_analysis.html').write_text('\n'.join(parts), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=ROOT/'results/comparison_30')
    parser.add_argument('--review', type=Path, default=ROOT.parent/'retrieve_ML/final_response_human_review_30.json')
    parser.add_argument('--quote-review', type=Path, default=ROOT.parent/'retrieve_ML/blind_top5_human_review_30.json')
    args = parser.parse_args()
    data = analyze(args.source, args.review, args.quote_review)
    write(args.source / 'human_review_analysis.json', data)
    report(data, args.source)
    print(json.dumps({k:v for k,v in data.items() if k!='rows'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
