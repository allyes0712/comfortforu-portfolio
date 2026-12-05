#!/usr/bin/env python3
"""Export a panel run using exact target-to-primary Situation matches only."""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
DEFAULT_LABEL_DIR = (
    AI_ROOT
    / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407"
)
DEFAULT_GENERATION_DIR = (
    AI_ROOT
    / "data/generated/worries/persona_situation_panel/persona1000_situation13_s3407"
)
LABEL_COMPONENT_FILES = (
    "labeled_understanding.jsonl",
)
GENERATION_COMPONENT_FILES = (
    "generated_worries.jsonl",
    "quality_judgments.jsonl",
)
COMPONENT_FILES = LABEL_COMPONENT_FILES + GENERATION_COMPONENT_FILES


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export rows whose target Situation equals extracted primary Situation."
    )
    parser.add_argument('--run-dir', type=Path, default=DEFAULT_LABEL_DIR)
    parser.add_argument('--generation-dir', type=Path, default=DEFAULT_GENERATION_DIR)
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument("--seed", type=int, default=3407)
    return parser.parse_args()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding='utf-8') as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {error}") from error
            if not isinstance(value, dict):
                raise ValueError(f"JSONL row must be an object: {path}:{line_number}")
            rows.append(value)
    return rows


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    temporary.replace(path)


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
    temporary.replace(path)


def latest_by_sample(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["sample_id"]): row for row in rows}


def is_primary_match(row: dict[str, Any]) -> bool:
    return row.get("target_situation") == row.get("predicted_situation_primary")


def split_personas(persona_ids: Iterable[str], seed: int) -> dict[str, list[str]]:
    ordered = sorted(set(persona_ids))
    random.Random(seed).shuffle(ordered)
    train_end = int(len(ordered) * 0.8)
    validation_end = train_end + int(len(ordered) * 0.1)
    return {
        'train': ordered[:train_end],
        'validation': ordered[train_end:validation_end],
        "test": ordered[validation_end:],
    }


def export_dataset(
    run_dir: Path,
    output_dir: Path,
    seed: int,
    generation_dir: Path | None = None,
) -> dict[str, Any]:
    generation_dir = (generation_dir or run_dir).resolve()
    final_rows = list(latest_by_sample(read_jsonl(run_dir / "all_results.jsonl")).values())
    kept_rows = [row for row in final_rows if is_primary_match(row)]
    excluded_rows = [row for row in final_rows if not is_primary_match(row)]
    kept_ids = {str(row["sample_id"]) for row in kept_rows}

    write_jsonl(output_dir / "all_results.jsonl", kept_rows)
    write_jsonl(output_dir / "excluded_secondary_only.jsonl", excluded_rows)

    component_counts: dict[str, int] = {}
    for filename in COMPONENT_FILES:
        source_dir = run_dir if filename in LABEL_COMPONENT_FILES else generation_dir
        rows_by_id = latest_by_sample(read_jsonl(source_dir / filename))
        missing_ids = kept_ids - set(rows_by_id)
        if missing_ids:
            preview = ', '.join(sorted(missing_ids)[:5])
            raise ValueError(f"{filename} is missing {len(missing_ids)} kept rows: {preview}")
        filtered = [rows_by_id[str(row["sample_id"])] for row in kept_rows]
        write_jsonl(output_dir / filename, filtered)
        component_counts[filename] = len(filtered)

    splits = split_personas((str(row["persona_id"]) for row in kept_rows), seed)
    split_rows: dict[str, list[dict[str, Any]]] = {}
    for name, persona_ids in splits.items():
        allowed = set(persona_ids)
        split_rows[name] = [
            row for row in kept_rows if str(row["persona_id"]) in allowed
        ]
        write_jsonl(output_dir / "splits" / f"{name}.jsonl", split_rows[name])

    persona_sets = {name: set(ids) for name, ids in splits.items()}
    if (
        persona_sets['train'] & persona_sets['validation']
        or persona_sets['train'] & persona_sets["test"]
        or persona_sets['validation'] & persona_sets["test"]
    ):
        raise AssertionError("Persona leakage detected between splits")

    manifest = {
        "source_run": str(run_dir.resolve()),
        "source_generation_run": str(generation_dir),
        "filter": "target_situation == predicted_situation_primary",
        "seed": seed,
        "source_final_count": len(final_rows),
        "kept_count": len(kept_rows),
        "excluded_count": len(excluded_rows),
        "kept_rate": len(kept_rows) / len(final_rows) if final_rows else None,
        "persona_count": len({str(row["persona_id"]) for row in kept_rows}),
        "component_row_count": component_counts,
        "target_distribution": dict(
            sorted(Counter(str(row["target_situation"]) for row in kept_rows).items())
        ),
        "excluded_target_to_primary": [
            {"target": target, "predicted_primary": primary, "count": count}
            for (target, primary), count in sorted(
                Counter(
                    (
                        str(row.get("target_situation")),
                        str(row.get("predicted_situation_primary")),
                    )
                    for row in excluded_rows
                ).items()
            )
        ],
        "splits": {
            "strategy": "persona_grouped_80_10_10",
            "persona_count": {name: len(ids) for name, ids in splits.items()},
            "row_count": {name: len(rows) for name, rows in split_rows.items()},
            "persona_ids": splits,
        },
    }
    write_json(output_dir / "manifest.json", manifest)
    return manifest


def main() -> None:
    args = parse_args()
    run_dir = args.run_dir.resolve()
    output_dir = (args.output_dir or run_dir / "strict_primary").resolve()
    if output_dir == run_dir:
        raise ValueError("Output directory must differ from the source run directory")
    manifest = export_dataset(
        run_dir, output_dir, args.seed, generation_dir=args.generation_dir
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
