#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from tqdm import tqdm


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(AI_ROOT / 'finetuning' / "src"))

from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config, resolve_config_path
from worry_model.pipeline import build_prompt, parse_and_validate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze and label worries with the configured model backend.")
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--model', help="override models.analysis.name_or_path")
    parser.add_argument('--backend', choices=("hf", "ollama"), help='override inference backend')
    parser.add_argument('--input', type=Path, help="override worry_analysis.input_file")
    parser.add_argument('--output', type=Path, help="override worry_analysis.output_file")
    parser.add_argument('--column', help="override worry_analysis.target_column")
    parser.add_argument('--limit', type=int, help="process at most this many input rows")
    return parser.parse_args()


def save_rows(rows: list[dict[str, Any]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8-sig")


def main() -> int:
    args = parse_args()
    config = load_pipeline_config(args.config)
    settings = dict(config["worry_analysis"])
    selected_model = model_config(config, "analysis", args.model)
    if args.backend:
        selected_model['backend'] = args.backend
    input_path = args.input.resolve() if args.input else resolve_config_path(config, settings['input_file'])
    output_path = args.output.resolve() if args.output else resolve_config_path(config, settings['output_file'])
    target_column = args.column or settings.get('target_column', 'worry')
    source = pd.read_csv(input_path)
    if target_column not in source.columns:
        raise ValueError(f"Missing target column {target_column!r} in {input_path}")
    if args.limit:
        source = source.head(args.limit)

    rows = pd.read_csv(output_path).to_dict("records") if output_path.exists() else []
    completed = {
        int(float(row["source_index"]))
        for row in rows
        if pd.notna(row.get("source_index")) and str(row.get("source_index", '')).strip()
    }
    pending = [(int(index), row) for index, row in source.iterrows() if int(index) not in completed]
    if not pending:
        print(f"[SKIP] {output_path} already covers all {len(source)} input rows")
        return 0

    generator = create_text_generator(selected_model)
    schema_version = settings.get("schema_version", 'v1')
    task = settings.get("task", "analysis")
    max_attempts = int(settings.get("max_attempts_per_row", 3))
    failures: list[dict[str, Any]] = []
    started_at = datetime.now(timezone.utc).isoformat()
    for index, source_row in tqdm(pending, desc="Gemma 4 worry analysis"):
        worry = str(source_row[target_column]).strip()
        result: dict[str, Any] | None = None
        for _ in range(max_attempts):
            response = generator.generate(
                build_prompt(schema_version, task, worry),
                max_new_tokens=int(settings.get("max_new_tokens", 512)),
                temperature=float(settings.get('temperature', 0.0)),
                top_p=float(settings.get('top_p', 1.0)),
            )
            result = parse_and_validate(schema_version, task, response)
            if result['valid']:
                break
        if not result or not result['valid']:
            failures.append({
                "source_index": index,
                'worry': worry,
                "errors": result["errors"] if result else ["no response"],
                "raw_response": result["raw_response"] if result else '',
            })
            continue

        payload = result['payload']
        if schema_version != 'v1':
            raise ValueError("Bulk training CSV output currently requires schema_version=v1")
        rows.append({
            "source_index": index,
            'worry': worry,
            "case": payload["case"],
            'emotion': json.dumps(payload['emotion'], ensure_ascii=False),
            "situation": json.dumps(payload["situation"], ensure_ascii=False),
            'behavior': payload['behavior'],
            "solution": payload["solution"],
            "model_id": selected_model['name_or_path'],
            "model_revision": selected_model.get("revision", ''),
            "prompt_version": settings.get("prompt_version", ''),
        })
        if len(rows) % int(settings.get("save_every", 25)) == 0:
            save_rows(rows, output_path)

    save_rows(rows, output_path)
    failure_path = output_path.with_suffix(output_path.suffix + ".failures.jsonl")
    failure_path.write_text(
        ''.join(json.dumps(item, ensure_ascii=False) + '\n' for item in failures), encoding='utf-8'
    )
    manifest = {
        "stage": "worry_analysis",
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "input_rows": len(source),
        "valid_rows": len(rows),
        "failed_rows": len(failures),
        "model": selected_model,
        "settings": settings,
        'input_file': str(input_path),
        'output_file': str(output_path),
    }
    output_path.with_suffix(output_path.suffix + ".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    print(f"[DONE] valid={len(rows)} failed={len(failures)} -> {output_path}")
    return 0 if not failures else 2


if __name__ == '__main__':
    raise SystemExit(main())
