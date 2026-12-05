"""Prepare final-retrieval candidates and run a resumable 1,000-pair Judge batch.

python -X utf8 AI/retrieve_ML/run_persona_batch.py --output <new-directory> --prepare-only
python -X utf8 AI/retrieve_ML/run_persona_batch.py --output <same-directory> --resume
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
from itertools import combinations
import json
from pathlib import Path
import random
import re
import sys
import time
from urllib.request import Request, urlopen

from run_persona_pilot import canonical, validate, write_json

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
INDEX = ROOT.parent / 'data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_jsonl(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pick_queries(worries, count, seed):
    buckets = defaultdict(list)
    for row in worries:
        buckets[row.get('predicted_situation_primary', 'unknown')].append(row)
    rng = random.Random(seed)
    keys = sorted(buckets)
    rng.shuffle(keys)
    for rows in buckets.values():
        rng.shuffle(rows)
    selected, personas = [], set()
    while len(selected) < count:
        before = len(selected)
        for key in keys:
            while buckets[key]:
                row = buckets[key].pop()
                if row['persona_id'] not in personas:
                    personas.add(row['persona_id'])
                    selected.append(row)
                    break
            if len(selected) == count:
                break
        if len(selected) == before:
            raise ValueError('Not enough distinct personas')
    return selected


def pair_indices(candidate_count, rng):
    if candidate_count < 6:
        raise ValueError('Need at least six candidates for ten distinct comparisons')
    stop = min(50, candidate_count)
    top_end = 10 if stop >= 31 else max(4, stop // 3)
    middle_end = 30 if stop >= 31 else max(top_end + 1, 2 * stop // 3)
    top = list(range(top_end))
    pools = [('top_vs_top', list(combinations(top, 2)), 5),
             ('top_vs_middle', [(a, b) for a in top for b in range(top_end, middle_end)], 3),
             ('top_vs_lower', [(a, b) for a in top for b in range(middle_end, stop)], 2)]
    return [(kind, a, b) for kind, pool, n in pools for a, b in rng.sample(pool, n)]


def prepare(out, args, model, resume=False):
    import numpy as np
    from retrieve.embeddinggemma import embed_to_npy
    from retrieve.records import metadata, safe_ids
    from retrieve.rerank import RerankConfig, normalized, rank_safe_candidates

    out.mkdir(parents=True, exist_ok=resume)
    prompt = (ROOT / 'persona_prompt.md').read_text(encoding='utf-8')
    if resume:
        old = read_json(out / 'manifest.json')
        if old['seed'] != args.seed or old['worries'] != args.worries or old['judge_model']['digest'] != model['digest']:
            raise ValueError('Preparation settings changed')
        if digest(out / 'prompt.txt') != old['prompt_sha256']:
            raise ValueError('Saved prompt changed')
        prompt = (out / 'prompt.txt').read_text(encoding='utf-8')
        if any(digest(INDEX / name) != value for name, value in old['index_hashes'].items()):
            raise ValueError('Index changed during preparation')
    else:
        (out / 'prompt.txt').write_text(prompt, encoding='utf-8')
    worries, quotes = read_jsonl(INDEX / 'worries.jsonl'), read_jsonl(INDEX / 'quotes.jsonl')
    index_manifest = read_json(INDEX / 'manifest.json')
    queries = pick_queries(worries, args.worries, args.seed)
    write_json(out / 'queries.json', queries)
    manifest = {'status': 'preparing', 'created_at': datetime.now(timezone.utc).isoformat(),
                'judge_model': model, 'seed': args.seed, 'worries': args.worries,
                'prompt_sha256': digest(out / 'prompt.txt'), 'index_manifest': index_manifest,
                'index_hashes': {name: digest(INDEX / name) for name in ('worries.jsonl', 'quotes.jsonl', 'worry_embeddings.npy', 'quote_case_embeddings.npy')},
                'options': {'temperature': 0.0, 'seed': args.seed, 'num_ctx': 8192, 'num_predict': 1024},
                'think': False, 'retrieval': 'query-prompt embeddings; top 50 worry safe-link union; heuristic top 50 quotes',
                'exclusion': 'Exclude all corpus worries with the query persona_id; one query per persona',
                'sampling': 'per worry: 5 top/top; 3 top/middle; 2 top/lower; ranks 1-10/11-30/31-50, or thirds for fewer than 31 candidates; random initial A/B order',
                'purpose': 'Judge-labeled training candidates; not an independent human evaluation set'}
    write_json(out / 'manifest.json', manifest)
    texts = [text for q in queries for text in (q['worry'], q['summary'])]
    embed_to_npy(texts, out / 'query_embeddings.npy', model=index_manifest['model'], role='query', url=args.url, batch_size=16)
    vectors = np.load(out / 'query_embeddings.npy')
    worry_vectors = normalized(np.load(INDEX / 'worry_embeddings.npy'), len(worries))
    quote_vectors = normalized(np.load(INDEX / 'quote_case_embeddings.npy'), len(quotes))
    links = [safe_ids(w) for w in worries]
    quote_ids = [str(q['quote_id']) for q in quotes]
    quote_meta = [metadata(q) for q in quotes]
    pairs, candidates = [], []
    rng = random.Random(args.seed)
    for i, query in enumerate(queries):
        sims = np.clip(worry_vectors @ vectors[i*2], -1, 1)
        excluded = [j for j, w in enumerate(worries) if w['persona_id'] == query['persona_id']]
        sims[excluded] = -np.inf
        case_sims = np.clip(quote_vectors @ vectors[i*2+1], -1, 1)
        matches, count, nearest = rank_safe_candidates(query, worries, quotes, links, quote_ids, quote_meta, sims, case_sims, RerankConfig(top_k=50))
        assert not set(excluded).intersection(map(int, nearest))
        for rank, match in enumerate(matches, 1):
            match['rank'] = rank
        candidates.append({'sample_id': query['sample_id'], 'persona_id': query['persona_id'],
                           'candidate_count': count, 'excluded_worry_count': len(excluded), 'matches': matches})
        for j, (kind, a, b) in enumerate(pair_indices(len(matches), rng)):
            if rng.random() < 0.5:
                a, b = b, a
            pairs.append({'pair_id': f'q{i+1:03d}-p{j+1:02d}', 'sample_id': query['sample_id'],
                          'persona_id': query['persona_id'], 'worry': query['worry'],
                          'situation': query.get('predicted_situation_primary'), 'comparison': kind,
                          'a': matches[a], 'b': matches[b]})
    write_json(out / 'candidates.json', candidates)
    write_json(out / 'pairs.json', pairs)
    manifest.update(status='prepared', pair_count=len(pairs), pairs_sha256=digest(out / 'pairs.json'))
    write_json(out / 'manifest.json', manifest)
    print(f'Prepared {len(pairs)} pairs from {len(queries)} worries', flush=True)


def compare(f, r):
    valid = 'canonical' in f and 'canonical' in r
    result = {'valid': valid}
    if valid:
        a, b = f['canonical'], r['canonical']
        result.update(preference_consistent=a['choice'] == b['choice'],
                      appropriateness_consistent=all(a[k] == b[k] for k in ('appropriate_a', 'appropriate_b')),
                      strength_difference=abs(a['strength'] - b['strength']))
        result['usable_strict_preference'] = result['preference_consistent'] and result['appropriateness_consistent'] and a['choice'] != 'tie'
        result['both_inappropriate_consistent'] = result['appropriateness_consistent'] and not a['appropriate_a'] and not a['appropriate_b']
    return result


def summarize(out, pairs, results, started, status):
    valid = [r for r in results if r['comparison']['valid']]
    summary = {'status': status, 'updated_at': datetime.now(timezone.utc).isoformat(),
               'total_pairs': len(pairs), 'completed_pairs': len(results), 'valid_pairs': len(valid),
               'invalid_calls': sum('error' in r[d] for r in results for d in ('forward', 'reverse')),
               'session_seconds': round(time.monotonic()-started, 1)}
    for key in ('preference_consistent', 'appropriateness_consistent', 'usable_strict_preference', 'both_inappropriate_consistent'):
        summary[key] = sum(r['comparison'][key] for r in valid)
    summary['preference_agreement_rate'] = summary['preference_consistent']/len(valid) if valid else None
    write_json(out / 'summary.json', summary)
    write_json(out / 'results.json', results)
    usable = []
    for pair, result in zip(pairs, results):
        if result['comparison'].get('usable_strict_preference'):
            winner = result['forward']['canonical']['choice'].lower()
            usable.append({**pair, 'preferred_quote_id': pair[winner]['quote_id'],
                           'judgments': {d: result[d]['canonical'] for d in ('forward', 'reverse')}})
    write_json(out / 'usable_preferences.json', usable)
    return summary


def run(out, args, model):
    manifest = read_json(out / 'manifest.json')
    if manifest['judge_model']['digest'] != model['digest'] or manifest['judge_model']['name'] != args.model:
        raise ValueError('Judge model differs from frozen manifest')
    if digest(out / 'prompt.txt') != manifest['prompt_sha256'] or digest(out / 'pairs.json') != manifest['pairs_sha256']:
        raise ValueError('Frozen prompt or pairs changed')
    pairs = read_json(out / 'pairs.json')
    template = (out / 'prompt.txt').read_text(encoding='utf-8')
    checkpoints = out / 'checkpoints'
    checkpoints.mkdir(exist_ok=True)
    started, results = time.monotonic(), []
    for pair in pairs:
        result = {'pair_id': pair['pair_id']}
        for direction, swapped in [('forward', False), ('reverse', True)]:
            path = checkpoints / f'{pair["pair_id"]}_{direction}.json'
            if path.exists():
                result[direction] = read_json(path)
                continue
            a, b = (pair['b'], pair['a']) if swapped else (pair['a'], pair['b'])
            mapping = {'USER_SITUATION': pair['worry'], 'QUOTE_A': a['quote'], 'QUOTE_B': b['quote']}
            prompt = re.sub(r'\{\{(USER_SITUATION|QUOTE_A|QUOTE_B)\}\}', lambda m: mapping[m[1]], template)
            payload = {'model': args.model, 'prompt': prompt, 'stream': False, 'format': 'json',
                       'think': manifest['think'], 'keep_alive': '30m', 'options': manifest['options']}
            record = {'presented_quote_a': a['quote_id'], 'presented_quote_b': b['quote_id']}
            start = time.monotonic()
            try:
                request = Request(args.url + '/api/generate', data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=600) as response:
                    body = json.load(response)
                record['response'] = body
                if body.get('done_reason') == 'length':
                    raise ValueError('Truncated response')
                judgment = validate(json.loads(body['response']))
                record['judgment'] = judgment
                record['canonical'] = canonical(judgment, swapped)
            except Exception as error:
                record['error'] = f'{type(error).__name__}: {error}'
                if 'response' not in record:
                    # Do not freeze a temporary connection failure as a completed judgment.
                    write_json(out / 'last_transport_error.json', record)
                    # Exit safely: rerun resumes this missing call without duplicate successes.
                    summarize(out, pairs, results, started, 'interrupted_transport')
                    raise
            record['seconds'] = round(time.monotonic()-start, 2)
            write_json(path, record)
            result[direction] = record
        result['comparison'] = compare(result['forward'], result['reverse'])
        results.append(result)
        summary = summarize(out, pairs, results, started, 'complete' if len(results) == len(pairs) else 'running')
        print(f'{len(results)}/{len(pairs)} pairs; agreement={summary["preference_agreement_rate"]}; usable={summary["usable_strict_preference"]}; invalid_calls={summary["invalid_calls"]}', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--worries', type=int, default=100)
    parser.add_argument('--seed', type=int, default=3407)
    parser.add_argument('--model', default='gemma4:31b')
    parser.add_argument('--url', default='http://127.0.0.1:11434')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    with urlopen(args.url + '/api/tags', timeout=20) as response:
        model = next(m for m in json.load(response)['models'] if m['name'] == args.model)
    if not args.resume:
        prepare(args.output, args, model)
    elif read_json(args.output / 'manifest.json')['status'] == 'preparing':
        prepare(args.output, args, model, resume=True)
    if not args.prepare_only:
        run(args.output, args, model)


if __name__ == '__main__':
    main()
