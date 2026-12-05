"""Run labeled dataset files through Judge, search-index build and Android export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.embeddinggemma import MODEL
from retrieve_emb.build_embeddinggemma_index import build, sha256, write_jsonl
from retrieve_emb.dataset_io import read_records, validate_corpus
from retrieve_emb.export_android_index import export_android_index
from retrieve_emb.run_worry_quote_full import DEFAULT_CONFIG, MODEL as CANDIDATE_MODEL, run, checkpoint_path


def run_dataset(
    worry_files: list[Path], quote_files: list[Path], output: Path, *,
    top_k: int = 50, candidate_model: str = CANDIDATE_MODEL,
    embedding_model: str = MODEL, config: Path = DEFAULT_CONFIG,
    model_artifact: Path | None = None, prepare_only: bool = False,
    resume: bool = False, max_pairs: int | None = None,
) -> dict:
    if top_k < 1:
        raise ValueError('top_k must be positive')
    output = output.resolve()
    worries = validate_corpus([r for p in worry_files for r in read_records(p)], 'worry')
    quotes = validate_corpus([r for p in quote_files for r in read_records(p)], 'quote')
    for row in worries:
        checkpoint_path(output, row['sample_id'])
    sources = [*worry_files, *quote_files, config]
    if model_artifact is not None:
        sources.append(model_artifact)
    if any(output == p.resolve() or output in p.resolve().parents for p in sources):
        raise ValueError('Input files must be outside the output run directory')
    contract = {
        'worries': [{'path': str(p.resolve()), 'sha256': sha256(p)} for p in worry_files],
        'quotes': [{'path': str(p.resolve()), 'sha256': sha256(p)} for p in quote_files],
        'top_k': min(top_k, len(quotes)), 'requested_top_k': top_k,
        'candidate_model': candidate_model, 'embedding_model': embedding_model,
        'config_sha256': sha256(config),
        'model_artifact_sha256': sha256(model_artifact) if model_artifact else None,
    }
    contract_path = output / 'dataset_contract.json'
    if resume:
        if not contract_path.exists() or json.loads(contract_path.read_text(encoding='utf-8')) != contract:
            raise ValueError('Dataset/config changed; use a new output directory instead of --resume')
    elif output.exists() and any(output.iterdir()):
        raise FileExistsError(f'Output exists; use --resume for unchanged data: {output}')
    else:
        output.mkdir(parents=True, exist_ok=True)
        contract_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2), encoding='utf-8')
    input_dir = output / 'inputs'
    input_dir.mkdir(exist_ok=True)
    worry_path, quote_path = input_dir / 'worries.jsonl', input_dir / 'quotes.jsonl'
    write_jsonl(worry_path, worries)
    write_jsonl(quote_path, quotes)
    judge_dir = output / 'judge'
    progress = run(
        output=judge_dir, worries_path=worry_path, quotes_path=quote_path,
        top_k=contract['top_k'], model=candidate_model,
        resume=(judge_dir / 'run_config.json').exists(), max_pairs=max_pairs,
        prepare_only=prepare_only, cache_dir=output / 'candidate_embeddings',
        config_path_override=config,
    )
    if prepare_only or progress['state'] != 'completed':
        return {'state': progress['state'], 'judge': progress}
    manifest = build(worry_path, quote_path, judge_dir / 'safe_quote_ids_by_worry.jsonl',
                     output / 'python_index', embedding_model, model_artifact=model_artifact)
    mobile = export_android_index(output / 'python_index', output / 'android_bundle')
    result = {'state': 'completed', 'python_index': 'python_index', 'android_bundle': 'android_bundle',
              'worries': manifest['indexed_worry_count'], 'quotes': manifest['quote_count'],
              'approved_links': manifest['approved_link_count'],
              'compatibility': mobile['target_runtime_compatibility']}
    (output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worries', type=Path, action='append', required=True)
    parser.add_argument('--quotes', type=Path, action='append', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--top-k', type=int, default=50)
    parser.add_argument('--candidate-model', default=CANDIDATE_MODEL)
    parser.add_argument('--embedding-model', default=MODEL)
    parser.add_argument('--model-artifact', type=Path)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--max-pairs', type=int)
    args = parser.parse_args()
    print(json.dumps(run_dataset(args.worries, args.quotes, args.output_dir, top_k=args.top_k,
        candidate_model=args.candidate_model, embedding_model=args.embedding_model,
        model_artifact=args.model_artifact, config=args.config, prepare_only=args.prepare_only,
        resume=args.resume, max_pairs=args.max_pairs), ensure_ascii=False, indent=2))
