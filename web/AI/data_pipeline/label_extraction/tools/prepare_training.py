#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(AI_ROOT / 'finetuning' / "src"))

from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, resolve_config_path
from worry_model.schema import normalize_record, validate_record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Validate, deduplicate, and promote labeled v1 data for training.')
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_rows(path: Path) -> tuple[list[dict[str, Any]], int]:
    frame = pd.read_csv(path)
    rows: list[dict[str, Any]] = []
    failures: list[str] = []
    seen: set[str] = set()
    duplicate_count = 0
    for index, raw in enumerate(frame.to_dict("records")):
        record = normalize_record(raw)
        errors = validate_record(record)
        if errors:
            failures.append(f"row {index}: {'; '.join(errors)}")
            continue
        key = record['worry'].strip()
        if key in seen:
            duplicate_count += 1
            continue
        seen.add(key)
        rows.append({
            'worry': record['worry'],
            "case": record["case"],
            'emotion': json.dumps(record['emotion'], ensure_ascii=False),
            "situation": json.dumps(record["situation"], ensure_ascii=False),
            'behavior': record['behavior'],
            "solution": record["solution"],
            "source_index": raw.get("source_index", index),
            "label_model_id": raw.get('model_id', ''),
            "label_model_revision": raw.get("model_revision", ''),
            "prompt_version": raw.get("prompt_version", ''),
        })
    if failures:
        preview = '\n'.join(failures[:10])
        raise ValueError(f"Invalid rows in {path} ({len(failures)} total):\n{preview}")
    return rows, duplicate_count


def save(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")


def main() -> int:
    args = parse_args()
    config = load_pipeline_config(args.config)
    settings = config.get('training_data')
    if not settings:
        raise ValueError("Missing pipeline config section: training_data")
    if settings.get("schema_version") != 'v1':
        raise ValueError("prepare_training currently supports schema_version=v1")

    train_input = resolve_config_path(config, settings['train_input'])
    test_input = resolve_config_path(config, settings["test_input"])
    train_output = resolve_config_path(config, settings['train_output'])
    test_output = resolve_config_path(config, settings["test_output"])
    train_rows, train_duplicates = canonical_rows(train_input)
    test_rows, test_duplicates = canonical_rows(test_input)
    test_worries = {row['worry'] for row in test_rows}
    before_overlap = len(train_rows)
    train_rows = [row for row in train_rows if row['worry'] not in test_worries]
    overlap_count = before_overlap - len(train_rows)
    if not train_rows or not test_rows:
        raise ValueError("Prepared train and test datasets must both be non-empty")

    save(train_rows, train_output)
    save(test_rows, test_output)
    manifest = {
        "stage": 'prepare_training',
        "created_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": 'v1',
        "inputs": {
            "train": {"path": str(train_input), "sha256": file_hash(train_input)},
            "test": {"path": str(test_input), "sha256": file_hash(test_input)},
        },
        "outputs": {
            "train": {"path": str(train_output), "rows": len(train_rows), "sha256": file_hash(train_output)},
            "test": {"path": str(test_output), "rows": len(test_rows), "sha256": file_hash(test_output)},
        },
        "removed": {
            "train_exact_duplicates": train_duplicates,
            "test_exact_duplicates": test_duplicates,
            "train_test_exact_overlap": overlap_count,
        },
    }
    train_output.parent.mkdir(parents=True, exist_ok=True)
    (train_output.parent / "gemma4_training_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    print(
        f"[DONE] train={len(train_rows)} test={len(test_rows)} "
        f"duplicates={train_duplicates + test_duplicates} overlap={overlap_count}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
