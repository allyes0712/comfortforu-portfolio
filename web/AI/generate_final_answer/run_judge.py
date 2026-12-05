"""Configurable axis-based evaluation of run_comparison results using Ollama."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

from run_comparison import ROOT, digest, read, write, validate as validate_response


def load_rubric(path):
    rubric = read(path)
    if not isinstance(rubric.get('version'), str) or not rubric['version'].strip():
        raise ValueError('Rubric requires a version')
    axes = rubric.get('axes')
    if not isinstance(axes, list) or not axes:
        raise ValueError('Rubric requires nonempty axes')
    ids = set()
    for axis in axes:
        key = axis.get('id', '')
        if not re.fullmatch(r'[a-z][a-z0-9_]*', key) or key in ids:
            raise ValueError('Axis IDs must be unique lowercase identifiers')
        ids.add(key)
        if any(not isinstance(axis.get(k), str) or not axis[k].strip() for k in ('name', 'description')):
            raise ValueError('Each axis requires name and description')
        anchors = axis.get('anchors', {})
        if set(anchors) != set('12345') or any(not isinstance(v, str) or not v.strip() for v in anchors.values()):
            raise ValueError('Each axis requires text anchors for all scores 1..5')
    return rubric


def render_prompt(template, rubric, payload):
    schema = {'axes': {a['id']: {'score': 3, 'reason': '구체적 판정 근거', 'evidence': []}
                       for a in rubric['axes']},
              'verdict': 'acceptable', 'overall_reason': '최종 판정 근거'}
    values = {'$rubric': rubric, '$input': payload, '$schema': schema}
    for key in values:
        if template.count(key) != 1:
            raise ValueError(f'Template requires exactly one {key}')
    return re.sub(r'\$rubric|\$input|\$schema',
                  lambda m: json.dumps(values[m[0]], ensure_ascii=False, indent=2), template)


def validate_judgment(value, rubric, payload):
    if not isinstance(value, dict) or set(value) != {'axes', 'verdict', 'overall_reason'}:
        raise ValueError('Invalid judgment keys')
    axes = value['axes']
    if not isinstance(axes, dict) or set(axes) != {a['id'] for a in rubric['axes']}:
        raise ValueError('Missing or unknown evaluation axes')
    texts = [payload['worry'], payload['comfort'], *payload['candidates']]
    for key, result in axes.items():
        if not isinstance(result, dict) or set(result) != {'score', 'reason', 'evidence'}:
            raise ValueError(f'{key}: invalid axis fields')
        score = result['score']
        if score is not None and (type(score) is not int or not 1 <= score <= 5):
            raise ValueError(f'{key}: score must be integer 1..5 or null')
        if not isinstance(result['reason'], str) or not result['reason'].strip():
            raise ValueError(f'{key}: reason required')
        evidence = result['evidence']
        if not isinstance(evidence, list) or any(not isinstance(e, str) or not e.strip()
                                                or not any(e in t for t in texts) for e in evidence):
            raise ValueError(f'{key}: evidence must be exact excerpts from input')
    if value['verdict'] not in ('deliverable', 'acceptable', 'inappropriate', 'abstain'):
        raise ValueError('Invalid verdict')
    if not isinstance(value['overall_reason'], str) or not value['overall_reason'].strip():
        raise ValueError('overall_reason required')
    return value


def prepare(args):
    rubric = load_rubric(args.rubric)
    template = args.prompt.read_text(encoding='utf-8')
    source = read(args.source)
    if not isinstance(source, list):
        raise ValueError('Source must be a run_comparison results.json array')
    eligible = [r for r in source if r.get('status') == 'ok']
    selected = eligible[args.offset:None if args.count is None else args.offset + args.count]
    if not selected or (args.count is not None and len(selected) != args.count):
        raise ValueError('Requested range exceeds successful responses')
    jobs, seen = [], set()
    for row in selected:
        key = row['job_id']
        if not isinstance(key, str) or key in seen:
            raise ValueError('Duplicate or invalid job_id')
        seen.add(key)
        if not isinstance(row['worry'], str) or not row['worry'].strip():
            raise ValueError('Missing worry')
        candidates = row['candidates']
        if any(not isinstance(q.get('quote'), str) or not q['quote'].strip() for q in candidates):
            raise ValueError('Invalid candidate quote')
        result = validate_response(row['result'], candidates)
        # Re-map indexes from the source candidates, never trust saved mapped quote text.
        payload = {'worry': row['worry'], 'candidates': [q['quote'] for q in candidates],
                   'selected_quotes': [{'quote_index': q['quote_index'], 'rank': q['rank']}
                                       for q in result['selected_quotes']], 'comfort': result['comfort']}
        jobs.append({'job_id': key, 'sample_id': row['sample_id'], 'method': row['method'],
                     'call_id': digest(key.encode()), 'input': payload,
                     'prompt': render_prompt(template, rubric, payload)})
    settings = {'model': args.model, 'url': args.url.rstrip('/'), 'think': False,
                'options': {'temperature': 0, 'seed': args.seed, 'num_ctx': args.num_ctx,
                            'num_predict': args.num_predict}}
    identity = {'source_sha256': digest(args.source.read_bytes()), 'rubric': rubric,
                'template': template, 'jobs': jobs, 'settings': settings}
    fingerprint = digest(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode())
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / 'manifest.json'
    if manifest.exists():
        if read(manifest)['fingerprint'] != fingerprint:
            raise ValueError('Inputs or configuration changed; choose a new --output')
    else:
        if any(out.iterdir()):
            raise ValueError('New output directory must be empty')
        write(manifest, {'fingerprint': fingerprint, 'created_at': datetime.now(timezone.utc).isoformat(),
                         'source': str(args.source.resolve()), 'source_sha256': identity['source_sha256'],
                         'settings': settings, 'source_count': len(source),
                         'skipped_unsuccessful': len(source) - len(eligible), 'call_count': len(jobs)})
        write(out / 'rubric.json', rubric)
        (out / 'prompt.txt').write_text(template, encoding='utf-8')
    write(out / 'jobs.json', jobs)
    (out / 'calls').mkdir(exist_ok=True)
    return jobs, rubric, settings


def summarize(out, jobs, rubric):
    records = []
    for job in jobs:
        path = out / 'calls' / (job['call_id'] + '.json')
        record = read(path) if path.exists() else {'status': 'pending'}
        records.append({k: v for k, v in job.items() if k != 'prompt'} | record)
    def aggregate(rows):
        valid = [r['judgment'] for r in rows if r['status'] == 'ok']
        axes = {}
        for axis in rubric['axes']:
            key = axis['id']
            scores = [r['axes'][key]['score'] for r in valid if r['axes'][key]['score'] is not None]
            axes[key] = {'scored_count': len(scores), 'abstained_count': len(valid) - len(scores),
                         'mean': sum(scores) / len(scores) if scores else None,
                         'distribution': dict(Counter(scores))}
        return {'statuses': dict(Counter(r['status'] for r in rows)),
                'verdicts': dict(Counter(r['verdict'] for r in valid)), 'axes': axes}
    summary = {'overall': aggregate(records), 'by_method': {
        m: aggregate([r for r in records if r['method'] == m]) for m in sorted({r['method'] for r in records})}}
    write(out / 'results.json', records)
    write(out / 'summary.json', summary)
    with (out / 'scores.csv').open('w', encoding='utf-8-sig', newline='') as target:
        fields = ['job_id', 'sample_id', 'method', 'status', 'error', 'verdict', 'overall_reason']
        fields += [a['id'] + suffix for a in rubric['axes'] for suffix in ('_score', '_reason', '_evidence')]
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        for record in records:
            row = {k: record.get(k, '') for k in fields[:5]}
            if record['status'] == 'ok':
                judgment = record['judgment']
                row.update({k: judgment[k] for k in ('verdict', 'overall_reason')})
                for key, axis in judgment['axes'].items():
                    for name, value in axis.items():
                        row[key + '_' + name] = json.dumps(value, ensure_ascii=False) if name == 'evidence' else value
            writer.writerow(row)
    return summary


def execute(args, jobs, rubric, settings):
    with urlopen(settings['url'] + '/api/tags', timeout=15) as response:
        models = json.load(response)['models']
    model = next((m for m in models if m['name'] == settings['model']), None)
    if not model or not model.get('digest'):
        raise ValueError('Requested Ollama model with digest not found')
    path = args.output / 'model.json'
    if path.exists() and read(path)['digest'] != model['digest']:
        raise ValueError('Judge model changed; choose a new --output')
    write(path, model)
    for job in jobs:
        path = args.output / 'calls' / (job['call_id'] + '.json')
        if path.exists() and (read(path)['status'] == 'ok' or not args.retry_errors):
            continue
        start = time.monotonic()
        record = {'status': 'error', 'started_at': datetime.now(timezone.utc).isoformat()}
        try:
            payload = {'model': settings['model'], 'prompt': job['prompt'], 'stream': False,
                       'format': 'json', 'think': settings['think'], 'options': settings['options']}
            request = Request(settings['url'] + '/api/generate', data=json.dumps(payload).encode(),
                              headers={'Content-Type': 'application/json'})
            with urlopen(request, timeout=args.timeout) as response:
                body = json.load(response)
            record['response'] = {k: v for k, v in body.items() if k != 'context'}
            if not body.get('done') or body.get('done_reason') == 'length':
                raise ValueError('Incomplete or truncated judgment')
            record['judgment'] = validate_judgment(json.loads(body['response']), rubric, job['input'])
            record['status'] = 'ok'
        except Exception as error:
            record['error'] = f'{type(error).__name__}: {error}'
        record['seconds'] = round(time.monotonic() - start, 2)
        if path.exists():
            old = read(path)
            record['previous_attempts'] = old.pop('previous_attempts', []) + [old]
        write(path, record)
        summarize(args.output, jobs, rubric)
        print(f'{job["job_id"]}: {record["status"]} ({record["seconds"]}s)', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'results/comparison_30/results.json')
    parser.add_argument('--prompt', type=Path, default=ROOT / 'judge_prompt.md')
    parser.add_argument('--rubric', type=Path, default=ROOT / 'judge_rubric.json')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', default='gemma4:31b')
    parser.add_argument('--url', default='http://127.0.0.1:11434')
    parser.add_argument('--count', type=int, help='Number of successful responses, not worries; default all')
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--seed', type=int, default=3407)
    parser.add_argument('--num-ctx', type=int, default=8192)
    parser.add_argument('--num-predict', type=int, default=4096)
    parser.add_argument('--timeout', type=float, default=300)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--retry-errors', action='store_true')
    args = parser.parse_args()
    if args.offset < 0 or (args.count is not None and args.count < 1) or min(args.timeout, args.num_ctx, args.num_predict) <= 0:
        parser.error('count, timeout and token limits must be positive; offset must be nonnegative')
    jobs, rubric, settings = prepare(args)
    summarize(args.output, jobs, rubric)
    print(f'Prepared {len(jobs)} judgments: {args.output.resolve()}', flush=True)
    if args.execute:
        execute(args, jobs, rubric, settings)
    summary = summarize(args.output, jobs, rubric)
    print(json.dumps(summary['overall'], ensure_ascii=False, indent=2))
    if args.execute and summary['overall']['statuses'].get('error'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
