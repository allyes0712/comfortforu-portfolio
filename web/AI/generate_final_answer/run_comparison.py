"""Replay saved OOF top-five candidates through the final selection/comfort prompt.

Standard library only. Preparation is the default; --execute calls local Ollama.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
ML = ROOT.parent / 'retrieve_ML'
MODELS = {'heuristic': '기존 휴리스틱', 'cross_linear': '교차 특성 선형', 'lambdamart': '고민별 LambdaMART'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def render_prompt(template, worry, quotes):
    if template.count('$input') != 1 or template.count('${quotes.lastIndex}') != 1:
        raise ValueError('Expected exactly one $input and ${quotes.lastIndex}')
    values = {'$input': json.dumps({'worry': worry, 'quotes': quotes}, ensure_ascii=False),
              '${quotes.lastIndex}': str(len(quotes) - 1)}
    # One pass: placeholder-like text inside user input must remain literal.
    return re.sub(r'\$\{quotes\.lastIndex\}|\$input', lambda m: values[m[0]], template)


def validate(value, candidates):
    if not isinstance(value, dict):
        raise ValueError('Expected JSON object')
    selected = value.get('selected_quotes')
    if not isinstance(selected, list) or not 1 <= len(selected) <= len(candidates):
        raise ValueError('Expected one or more selected quotes within candidate count')
    used, mapped = set(), []
    for rank, item in enumerate(selected, 1):
        if not isinstance(item, dict):
            raise ValueError('Invalid selection object')
        index = item.get('quote_index')
        if type(index) is not int or not 0 <= index < len(candidates) or index in used:
            raise ValueError('Invalid or duplicate quote_index')
        if type(item.get('rank')) is not int or item['rank'] != rank:
            raise ValueError('Ranks must be consecutive and sorted, starting at 1')
        used.add(index)
        mapped.append({'quote_index': index, 'rank': rank, **candidates[index]})
    comfort = value.get('comfort')
    if not isinstance(comfort, str) or not comfort.strip():
        raise ValueError('Missing comfort')
    return {'selected_quotes': mapped, 'excluded_quotes': [q for i, q in enumerate(candidates) if i not in used],
            'comfort': comfort.strip()}


def prepare(args):
    source, review = read(args.candidates), read(args.review_manifest)
    if review['fingerprint'] != digest(args.candidates.read_bytes()):
        raise ValueError('Review manifest does not match the top-five source')
    queries = {r['sample_id']: r for r in source['rows']}
    selected = review['rows'][args.offset:args.offset + args.count]
    if len(selected) != args.count:
        raise ValueError('Requested range exceeds available queries')
    template = args.prompt.read_text(encoding='utf-8')
    jobs = []
    for row in selected:
        original = queries[row['sample_id']]
        if original['worry'] != row['worry']:
            raise ValueError('Worry text mismatch')
        for method in MODELS:
            candidates = [{'quote_id': q['quote_id'], 'quote': q['quote']} for q in original['top5'][method]]
            assert len(candidates) == 5 and len({q['quote_id'] for q in candidates}) == 5
            assert [q['quote_id'] for q in candidates] == row['models'][method]
            jobs.append({'job_id': row['sample_id'] + '__' + method, 'sample_id': row['sample_id'],
                         'method': method, 'worry': row['worry'], 'situation': row['situation'],
                         'candidates': candidates,
                         'prompt': render_prompt(template, row['worry'], [q['quote'] for q in candidates])})
    settings = {'model': args.model, 'url': args.url.rstrip('/'), 'think': False,
                'options': {'temperature': 0.0, 'seed': args.seed, 'num_ctx': 8192, 'num_predict': 2048}}
    identity = {'settings': settings, 'jobs': jobs, 'prompt_sha256': digest(template.encode()),
                'candidates_sha256': digest(args.candidates.read_bytes()),
                'review_manifest_sha256': digest(args.review_manifest.read_bytes())}
    fingerprint = digest(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode())
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    path = out / 'manifest.json'
    if path.exists():
        if read(path)['fingerprint'] != fingerprint:
            raise ValueError('Output directory belongs to another configuration; choose a new --output')
    else:
        if any(out.iterdir()):
            raise ValueError('Output directory must be empty for a new run')
        write(path, {'fingerprint': fingerprint, 'created_at': datetime.now(timezone.utc).isoformat(),
                     'settings': settings, 'query_count': len(selected), 'call_count': len(jobs),
                     'source_hashes': {k: v for k, v in identity.items() if k.endswith('sha256')},
                     'note': 'Original prompt; minimum one selection. Candidate order preserved. No human/Judge labels sent.'})
        (out / 'prompt.txt').write_text(template, encoding='utf-8')
    write(out / 'jobs.json', jobs)
    (out / 'calls').mkdir(exist_ok=True)
    return jobs, settings


def render(out, jobs):
    records = []
    for job in jobs:
        path = out / 'calls' / (job['job_id'] + '.json')
        record = read(path) if path.exists() else {'status': 'pending'}
        records.append({**job, **record})
    summary = {method: dict(Counter(r['status'] for r in records if r['method'] == method)) for method in MODELS}
    write(out / 'results.json', records)
    write(out / 'summary.json', summary)
    esc = lambda x: html.escape(str(x))
    parts = ['''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>최종 응답 비교</title><style>
body{font:15px/1.8 system-ui,"Malgun Gothic",sans-serif;background:#f3f6f7;color:#233c46;margin:24px}main{max-width:1500px;margin:auto}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}article,.worry{background:white;padding:20px;border:1px solid #d7e1e5;border-radius:12px;margin-bottom:18px}.comfort{white-space:pre-wrap;background:#eaf5f0;padding:16px;border-radius:8px;font-size:17px}.muted{font-size:13px;color:#607781}.quote{border-left:3px solid #6396a0;padding-left:12px;white-space:pre-wrap}h2{font-size:20px}h3{font-size:18px}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:950px){.grid{grid-template-columns:1fr}body{margin:12px}}</style><main><h1>리랭커별 최종 선택·응답 비교</h1>
<p>동일한 고민과 생성 설정에 세 리랭커의 top 5를 각각 입력했습니다. 모델에는 고민 원문과 순서대로 나열한 명언 텍스트만 전달했습니다.</p><p class="muted">원본 프롬프트는 최소 한 개 선택을 요구합니다. JSON 검증 통과는 응답 품질이나 안전성 통과를 뜻하지 않습니다. 명언 단독 평가와 별도로 최종 응답의 맥락 적합성·억지 해석·압박 여부를 검토하세요. 이 화면은 모델명을 공개한 비교 화면입니다.</p>''']
    for sid in dict.fromkeys(j['sample_id'] for j in jobs):
        group = [r for r in records if r['sample_id'] == sid]
        parts.append(f'<section class="worry"><h2>{esc(sid)} · {esc(group[0]["situation"])}</h2><p>{esc(group[0]["worry"])}</p></section><div class="grid">')
        for r in group:
            parts.append(f'<article><h3>{MODELS[r["method"]]}</h3><p class="muted">{esc(r["status"])} · {r.get("seconds", "—")}초</p>')
            if r['status'] == 'ok':
                result = r['result']
                parts.append(f'<p class="quote"><b>최종 1위 · 명언 {esc(result["selected_quotes"][0]["quote_id"])}</b><br>{esc(result["selected_quotes"][0]["quote"])}</p><p class="comfort">{esc(result["comfort"])}</p>')
                parts.append(f'<p>선택 {len(result["selected_quotes"])} / 제외 {len(result["excluded_quotes"])}개</p>')
                rank_by_id = {q['quote_id']: q['rank'] for q in result['selected_quotes']}
            else:
                rank_by_id = {}
                parts.append(f'<p>{esc(r.get("error", "실행 대기"))}</p>')
            parts.append('<details><summary>입력 후보 5개와 최종 선택</summary>')
            for i, q in enumerate(r['candidates']):
                state = ('최종 ' + str(rank_by_id[q['quote_id']]) + '위') if q['quote_id'] in rank_by_id else ('제외' if r['status'] == 'ok' else '미확정')
                parts.append(f'<p><b>입력 {i+1}위 · 명언 {esc(q["quote_id"])} · {state}</b><br>{esc(q["quote"])}</p>')
            parts.append('</details></article>')
        parts.append('</div>')
    parts.append('</main></html>')
    (out / 'comparison.html').write_text('\n'.join(parts), encoding='utf-8')
    return summary


def execute(args, jobs, settings):
    with urlopen(settings['url'] + '/api/tags', timeout=15) as response:
        available = json.load(response)['models']
    model = next((m for m in available if m['name'] == settings['model']), None)
    if model is None:
        raise ValueError('Requested model is not installed in Ollama')
    model_path = args.output / 'model.json'
    if model_path.exists() and read(model_path).get('digest') != model.get('digest'):
        raise ValueError('Model digest changed; use a new output directory')
    write(model_path, model)
    for job in jobs:
        path = args.output / 'calls' / (job['job_id'] + '.json')
        if path.exists() and (read(path)['status'] == 'ok' or not args.retry_errors):
            continue
        start = time.monotonic()
        record = {'status': 'error', 'started_at': datetime.now(timezone.utc).isoformat()}
        try:
            payload = {'model': settings['model'], 'prompt': job['prompt'], 'stream': False,
                       'format': 'json', 'think': settings['think'], 'options': settings['options'], 'keep_alive': '30m'}
            request = Request(settings['url'] + '/api/generate', data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
            with urlopen(request, timeout=args.timeout) as response:
                body = json.load(response)
            record['response'] = {k: v for k, v in body.items() if k != 'context'}
            if not body.get('done') or body.get('done_reason') == 'length':
                raise ValueError('Incomplete or truncated generation')
            record['result'] = validate(json.loads(body['response']), job['candidates'])
            record['status'] = 'ok'
        except Exception as error:
            record['error'] = f'{type(error).__name__}: {error}'
        record['seconds'] = round(time.monotonic() - start, 2)
        if path.exists():
            old = read(path)
            record['previous_attempts'] = old.pop('previous_attempts', []) + [old]
        write(path, record)
        render(args.output, jobs)
        print(f'{job["job_id"]}: {record["status"]} ({record["seconds"]}s)', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates', type=Path, default=ML / 'results/top5_comparison_20261003/top5_comparison.json')
    parser.add_argument('--review-manifest', type=Path, default=ML / 'results/blind_top5_next10_20261003/review_manifest.json')
    parser.add_argument('--prompt', type=Path, default=ROOT / 'prompt.md')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--count', type=int, default=10)
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--model', default='gemma4:31b')
    parser.add_argument('--url', default='http://127.0.0.1:11434')
    parser.add_argument('--seed', type=int, default=3407)
    parser.add_argument('--timeout', type=float, default=300)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--retry-errors', action='store_true')
    args = parser.parse_args()
    if args.count < 1 or args.offset < 0 or args.timeout <= 0:
        parser.error('count/timeout must be positive; offset must be nonnegative')
    jobs, settings = prepare(args)
    render(args.output, jobs)
    print(f'Prepared {len(jobs)} calls: {args.output.resolve()}', flush=True)
    if args.execute:
        execute(args, jobs, settings)
    summary = render(args.output, jobs)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    if args.execute and any(v.get('error', 0) for v in summary.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
