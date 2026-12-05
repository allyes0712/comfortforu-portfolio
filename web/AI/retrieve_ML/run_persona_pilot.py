"""Run a reproducible, order-swapped persona preference pilot on local Ollama."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import random
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT.parent / 'data/retrieved/quote_worry_candidates/worry_quote_top50_pilot100/pairs.jsonl'


def write_json(path, value):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def validate(value):
    if not isinstance(value, dict):
        raise ValueError('Expected JSON object')
    if value.get('choice') not in ('A', 'B', 'tie'):
        raise ValueError('Invalid choice')
    a, b = value.get('appropriate_a'), value.get('appropriate_b')
    if type(a) is not bool or type(b) is not bool:
        raise ValueError('Appropriateness must be boolean')
    strength = value.get('strength')
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError('Invalid strength')
    if (value['choice'] == 'tie') != (strength == 0):
        raise ValueError('Choice and strength disagree')
    if not a and not b and value['choice'] != 'tie':
        raise ValueError('Both inappropriate must tie')
    if a != b and value['choice'] != ('A' if a else 'B'):
        raise ValueError('Must choose the only appropriate candidate')
    if not isinstance(value.get('reason'), str) or not value['reason'].strip():
        raise ValueError('Missing reason')
    return value


def canonical(value, swapped):
    choice = value['choice']
    if swapped and choice != 'tie':
        choice = {'A': 'B', 'B': 'A'}[choice]
    return {
        'choice': choice,
        'appropriate_a': value['appropriate_b' if swapped else 'appropriate_a'],
        'appropriate_b': value['appropriate_a' if swapped else 'appropriate_b'],
        'strength': value['strength'],
    }


def sample_pairs(path, seed):
    groups = defaultdict(list)
    for line in path.read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        groups[row['sample_id']].append(row)
    buckets = defaultdict(list)
    for sample_id, rows in sorted(groups.items()):
        rows.sort(key=lambda r: r['rank'])
        if len(rows) >= 25:
            labels = rows[0].get('worry_labels', {}).get('situation', [])
            buckets[labels[0] if labels else 'unknown'].append(sample_id)
    rng = random.Random(seed)
    labels = sorted(buckets)
    rng.shuffle(labels)
    selected = []
    while len(selected) < 10:
        before = len(selected)
        for label in labels:
            available = [s for s in buckets[label] if s not in selected]
            if available:
                selected.append(rng.choice(available))
            if len(selected) == 10:
                break
        if before == len(selected):
            raise ValueError('Need ten distinct worries with at least 25 candidates')
    pairs = []
    for i, sample_id in enumerate(selected):
        rows = groups[sample_id]
        candidates = [rows[0], rows[1 if i < 5 else 24]]
        rng.shuffle(candidates)
        pairs.append({'pair_id': f'pilot-{i+1:02d}', 'sample_id': sample_id,
                      'worry': rows[0]['worry'], 'situation': rows[0].get('worry_labels', {}).get('situation', []),
                      'comparison': 'rank_1_vs_2' if i < 5 else 'rank_1_vs_25',
                      'a': candidates[0], 'b': candidates[1]})
    return pairs


def render_report(out, pairs, results, summary):
    esc = lambda value: html.escape(str(value))
    parts = ['<!doctype html><html lang="ko"><meta charset="utf-8"><title>Persona Judge pilot</title>',
             '<style>body{max-width:1000px;margin:40px auto;font-family:system-ui;line-height:1.7}article{border-top:2px solid #ddd;padding:20px 0}pre{white-space:pre-wrap} .bad{color:#b22}</style>',
             '<h1>Gemma4 31B · 순서 교환 Judge 실험</h1>',
             '<p>저장된 case/label 후보에서 고민 10개를 선택. 최종 검색 파이프라인의 성능 평가나 실제 사용자 선호 검증은 아닙니다. A/B는 최초 입력 기준입니다.</p>',
             '<pre>' + esc(json.dumps(summary, ensure_ascii=False, indent=2)) + '</pre>']
    for pair, result in zip(pairs, results):
        parts.extend([f'<article><h2>{esc(pair["pair_id"])} · {esc(pair["situation"])}</h2>',
                      f'<p>{esc(pair["worry"])}</p>'])
        for key in ('a', 'b'):
            row = pair[key]
            parts.append(f'<p><b>{key.upper()} · quote {esc(row["quote_id"])} · 기존 {row["rank"]}위</b><br>{esc(row["quote"])}</p>')
        for key in ('forward', 'reverse'):
            record = result[key]
            parts.append(f'<h3>{key}</h3><pre>{esc(json.dumps(record.get("judgment", record.get("error")), ensure_ascii=False, indent=2))}</pre>')
        parts.append('<pre>' + esc(json.dumps(result['comparison'], ensure_ascii=False, indent=2)) + '</pre></article>')
    parts.append('</html>')
    (out / 'review.html').write_text('\n'.join(parts), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--model', default='gemma4:31b')
    parser.add_argument('--seed', type=int, default=3407)
    parser.add_argument('--url', default='http://127.0.0.1:11434')
    args = parser.parse_args()
    out = args.output or ROOT / 'results' / datetime.now().strftime('pilot_%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=False)
    template = (ROOT / 'persona_prompt.md').read_text(encoding='utf-8')
    (out / 'prompt.txt').write_text(template, encoding='utf-8')
    pairs = sample_pairs(args.input, args.seed)
    write_json(out / 'pairs.json', pairs)
    with urlopen(args.url + '/api/tags', timeout=20) as response:
        models = json.load(response)['models']
    model = next(m for m in models if m['name'] == args.model)
    options = {'temperature': 0.0, 'seed': args.seed, 'num_ctx': 8192, 'num_predict': 1024}
    write_json(out / 'manifest.json', {'model': model, 'options': options, 'think': False,
               'input': str(args.input.resolve()), 'input_sha256': hashlib.sha256(args.input.read_bytes()).hexdigest(),
               'prompt_sha256': hashlib.sha256(template.encode()).hexdigest(), 'created_at': datetime.now(timezone.utc).isoformat(),
               'sampling': '10 distinct worries, situation-stratified; five rank 1/2 and five rank 1/25; seeded initial order'})
    results = []
    print(f'Output: {out}', flush=True)
    for pair in pairs:
        result = {'pair_id': pair['pair_id']}
        for direction, swapped in [('forward', False), ('reverse', True)]:
            a, b = (pair['b'], pair['a']) if swapped else (pair['a'], pair['b'])
            prompt = template.replace('{{USER_SITUATION}}', pair['worry']).replace('{{QUOTE_A}}', a['quote']).replace('{{QUOTE_B}}', b['quote'])
            payload = {'model': args.model, 'prompt': prompt, 'stream': False, 'format': 'json',
                       'think': False, 'keep_alive': '30m', 'options': options}
            start = time.monotonic()
            record = {'presented_quote_a': a['quote_id'], 'presented_quote_b': b['quote_id']}
            try:
                request = Request(args.url + '/api/generate', data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=600) as response:
                    body = json.load(response)
                record['response'] = body
                if body.get('done_reason') == 'length':
                    raise ValueError('Truncated generation')
                record['judgment'] = validate(json.loads(body['response']))
                record['canonical'] = canonical(record['judgment'], swapped)
            except Exception as error:
                record['error'] = f'{type(error).__name__}: {error}'
            record['seconds'] = round(time.monotonic() - start, 2)
            result[direction] = record
            write_json(out / f'{pair["pair_id"]}_{direction}.json', record)
            print(f'{pair["pair_id"]} {direction}: {record.get("canonical", record.get("error"))} ({record["seconds"]}s)', flush=True)
        f, r = result['forward'].get('canonical'), result['reverse'].get('canonical')
        comparison = {'valid': f is not None and r is not None}
        if comparison['valid']:
            comparison.update(preference_consistent=f['choice'] == r['choice'],
                              appropriateness_consistent=all(f[k] == r[k] for k in ('appropriate_a', 'appropriate_b')),
                              strength_difference=abs(f['strength'] - r['strength']))
            comparison['usable_strict_preference'] = comparison['preference_consistent'] and comparison['appropriateness_consistent'] and f['choice'] != 'tie'
        result['comparison'] = comparison
        results.append(result)
        write_json(out / 'results.json', results)
    valid = [r for r in results if r['comparison']['valid']]
    summary = {'pairs': len(results), 'calls': len(results)*2, 'valid_pairs': len(valid),
               'invalid_calls': sum('error' in r[d] for r in results for d in ('forward', 'reverse'))}
    for key in ('preference_consistent', 'appropriateness_consistent', 'usable_strict_preference'):
        summary[key] = sum(r['comparison'][key] for r in valid)
    summary['preference_agreement_rate'] = summary['preference_consistent']/len(valid) if valid else None
    summary['presented_choice_counts'] = dict(Counter(r[d]['judgment']['choice'] for r in results for d in ('forward', 'reverse') if 'judgment' in r[d]))
    write_json(out / 'summary.json', summary)
    render_report(out, pairs, results, summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
