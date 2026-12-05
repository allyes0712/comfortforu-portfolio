#!/usr/bin/env python3
"""Label an existing generated Worry run into data/labeled/worries."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / "finetuning" / "src"
NEMOTRON = PIPELINE_ROOT / "worry_generation" / "nemotron_generation"
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(NEMOTRON))
sys.path.insert(0, str(PIPELINE_ROOT))

from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from label_extraction import LABEL_PROMPT_VERSION, extract_worry_labels
from run_nemotron_balanced_generation import (
    append_jsonl,
    atomic_write_json,
    atomic_write_jsonl,
    read_jsonl,
    result_row,
    utc_now,
)
from worry_model.schema_v2 import SCHEMA_VERSION


DEFAULT_GENERATION_DIR = (
    AI_ROOT / "data/generated/worries/persona_situation_panel/persona1000_situation13_s3407"
)
DEFAULT_OUTPUT_DIR = (
    AI_ROOT / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation-dir", type=Path, default=DEFAULT_GENERATION_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--label-model")
    parser.add_argument("--backend", choices=("hf", "ollama"))
    parser.add_argument("--max-label-retries", type=int, default=3)
    parser.add_argument("--max-samples", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--import-legacy-checkpoint",
        type=Path,
        help="One-time import of the former generated-run relabel_checkpoint.jsonl.",
    )
    return parser.parse_args()


def latest_by_sample(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["sample_id"]): row for row in rows}


def split_personas(persona_ids: list[str], seed: int) -> dict[str, list[str]]:
    ordered = sorted(set(persona_ids))
    random.Random(seed).shuffle(ordered)
    train_end = int(len(ordered) * 0.8)
    validation_end = train_end + int(len(ordered) * 0.1)
    return {
        "train": ordered[:train_end],
        "validation": ordered[train_end:validation_end],
        "test": ordered[validation_end:],
    }


def write_splits(output: Path, rows: list[dict[str, Any]], seed: int) -> None:
    splits = split_personas([str(row["persona_id"]) for row in rows], seed)
    row_counts: dict[str, int] = {}
    for name, persona_ids in splits.items():
        allowed = set(persona_ids)
        selected = [row for row in rows if str(row["persona_id"]) in allowed]
        atomic_write_jsonl(output / "splits" / f"{name}.jsonl", selected)
        row_counts[name] = len(selected)
    atomic_write_json(output / "splits" / "manifest.json", {
        "seed": seed,
        "strategy": "persona_grouped_80_10_10",
        "persona_count": {name: len(ids) for name, ids in splits.items()},
        "row_count": row_counts,
        "persona_ids": splits,
    })


def build_run_config(
    generation_dir: Path,
    generation_config: dict[str, Any],
    generated_count: int,
    label_model: str,
    generation_prompt_version: str | None = None,
) -> dict[str, Any]:
    return {
        "generation_dir": str(generation_dir.resolve()),
        "generated_count": generated_count,
        "generation_model": generation_config.get("generation_model"),
        "generation_prompt_version": (
            generation_config.get("generation_prompt_version")
            or generation_prompt_version
        ),
        "seed": int(generation_config.get("seed", 3407)),
        "label_model": label_model,
        "label_prompt_version": LABEL_PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
    }


def assert_resume_config(existing: dict[str, Any], expected: dict[str, Any]) -> None:
    mismatches = {
        key: {"existing": existing.get(key), "requested": value}
        for key, value in expected.items()
        if existing.get(key) != value
    }
    if mismatches:
        raise ValueError(f"Label resume configuration mismatch: {mismatches}")


def update_resumable_config(
    existing: dict[str, Any], expected: dict[str, Any]
) -> dict[str, Any]:
    previous_count = int(existing.get("generated_count", 0))
    current_count = int(expected["generated_count"])
    if current_count < previous_count:
        raise ValueError("Source generation count decreased since the label run started")
    comparable = dict(existing)
    comparable["generated_count"] = current_count
    if comparable.get("generation_prompt_version") is None:
        comparable["generation_prompt_version"] = expected["generation_prompt_version"]
    assert_resume_config(comparable, expected)
    return {**existing, **expected}


def _validate_sources(
    assignments: list[dict[str, Any]],
    generated: list[dict[str, Any]],
    qualities: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    assignment_by_id = latest_by_sample(assignments)
    quality_by_id = latest_by_sample(qualities)
    generated_ids = {str(row["sample_id"]) for row in generated}
    if len(generated_ids) != len(generated):
        raise ValueError("generated_worries.jsonl contains duplicate sample_id rows")
    for filename, available in (
        ("personas.jsonl", set(assignment_by_id)),
        ("quality_judgments.jsonl", set(quality_by_id)),
    ):
        missing = generated_ids - available
        if missing:
            raise ValueError(f"{filename} is missing {len(missing)} generated rows")
    return assignment_by_id, quality_by_id


def _import_checkpoint(path: Path, generated_ids: set[str]) -> list[dict[str, Any]]:
    rows = read_jsonl(path)
    imported: list[dict[str, Any]] = []
    for row in rows:
        sample_id = str(row.get("sample_id"))
        labeled = row.get("labeled")
        combined = row.get("combined")
        if sample_id not in generated_ids or not isinstance(labeled, dict) or not isinstance(combined, dict):
            raise ValueError(f"Invalid legacy checkpoint row: {sample_id}")
        if labeled.get("label_prompt_version") != LABEL_PROMPT_VERSION:
            raise ValueError(f"Legacy checkpoint prompt mismatch: {sample_id}")
        imported.append({"sample_id": sample_id, "labeled": labeled, "combined": combined})
    if len(latest_by_sample(imported)) != len(imported):
        raise ValueError("Legacy checkpoint contains duplicate sample_id rows")
    return imported


def _materialize(
    output: Path,
    generated: list[dict[str, Any]],
    checkpoint_by_id: dict[str, dict[str, Any]],
    failure_rows: list[dict[str, Any]],
    seed: int,
) -> dict[str, Any]:
    ordered = [checkpoint_by_id[str(row["sample_id"])] for row in generated if str(row["sample_id"]) in checkpoint_by_id]
    labeled = [row["labeled"] for row in ordered]
    combined = [row["combined"] for row in ordered]
    atomic_write_jsonl(output / "labeled_understanding.jsonl", labeled)
    atomic_write_jsonl(output / "all_results.jsonl", combined)
    unresolved = {str(row["sample_id"]) for row in failure_rows} - set(checkpoint_by_id)
    statistics = {
        "source_generated_count": len(generated),
        "labeled_count": len(combined),
        "remaining_count": len(generated) - len(combined),
        "unresolved_failure_count": len(unresolved),
        "primary_match_count": sum(bool(row["primary_match"]) for row in combined),
        "inclusive_match_count": sum(bool(row["inclusive_match"]) for row in combined),
        "target_distribution": dict(sorted(Counter(str(row["target_situation"]) for row in combined).items())),
        "updated_at": utc_now(),
    }
    atomic_write_json(output / "statistics.json", statistics)
    if len(combined) == len(generated):
        write_splits(output, combined, seed)
    return statistics


def run_labeling(
    generation_dir: Path,
    output: Path,
    labeler: Any,
    *,
    label_model: str,
    max_retries: int,
    max_samples: int | None,
    resume: bool,
    legacy_checkpoint: Path | None = None,
) -> int:
    generation_dir = generation_dir.resolve()
    output = output.resolve()
    if output == generation_dir or generation_dir in output.parents:
        raise ValueError("Label output must not be inside the generation run")
    generation_config_path = generation_dir / "run_config.json"
    generation_config = json.loads(generation_config_path.read_text(encoding="utf-8"))
    assignments = read_jsonl(generation_dir / "personas.jsonl")
    generated = read_jsonl(generation_dir / "generated_worries.jsonl")
    qualities = read_jsonl(generation_dir / "quality_judgments.jsonl")
    assignment_by_id, quality_by_id = _validate_sources(assignments, generated, qualities)
    source_snapshot = {
        str(row['sample_id']): hashlib.sha256(json.dumps({
            'generated': row,
            'assignment': assignment_by_id[str(row['sample_id'])],
            'quality': quality_by_id[str(row['sample_id'])],
        }, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
        for row in generated
    }
    snapshot_path = output / 'source_snapshot.json'
    generation_prompt_version = (
        generated[0].get("prompt_version") if generated else None
    )
    expected = build_run_config(
        generation_dir,
        generation_config,
        len(generated),
        label_model,
        generation_prompt_version=generation_prompt_version,
    )
    checkpoint_path = output / "label_checkpoint.jsonl"
    failure_path = output / "label_failures.jsonl"
    config_path = output / "run_config.json"

    if resume:
        if not snapshot_path.exists():
            raise ValueError('Legacy label run has no source snapshot; use a new output directory')
        previous_snapshot = json.loads(snapshot_path.read_text(encoding='utf-8'))
        if any(source_snapshot.get(key) != digest for key, digest in previous_snapshot.items()):
            raise ValueError('Previously labeled source data changed or was removed; use a new output directory')
        if not config_path.exists():
            raise FileNotFoundError(f"Label run config does not exist: {config_path}")
        existing_config = json.loads(config_path.read_text(encoding="utf-8"))
        updated_config = update_resumable_config(existing_config, expected)
        if updated_config != existing_config:
            atomic_write_json(config_path, updated_config)
        checkpoint = read_jsonl(checkpoint_path)
    else:
        if output.exists() and any(output.iterdir()):
            raise FileExistsError(f"Label output exists; use --resume: {output}")
        output.mkdir(parents=True, exist_ok=True)
        checkpoint = _import_checkpoint(legacy_checkpoint, {str(row['sample_id']) for row in generated}) if legacy_checkpoint else []
        atomic_write_jsonl(checkpoint_path, checkpoint)
        atomic_write_jsonl(failure_path, [])
        atomic_write_json(config_path, {**expected, "created_at": utc_now()})

    atomic_write_json(snapshot_path, source_snapshot)

    checkpoint_by_id = latest_by_sample(checkpoint)
    pending = [row for row in generated if str(row["sample_id"]) not in checkpoint_by_id]
    if max_samples is not None:
        pending = pending[:max_samples]
    seed = expected["seed"]
    print(f"[LABEL START] source={len(generated)} completed={len(checkpoint_by_id)} this_invocation={len(pending)} output={output}", flush=True)

    for generated_row in pending:
        sample_id = str(generated_row["sample_id"])
        assignment = assignment_by_id[sample_id]
        candidate_index = int(generated_row.get("candidate_index", 1))
        candidate_seed = seed + int(assignment["sequence"]) * 10_000 + candidate_index * 100
        understanding, validation = extract_worry_labels(
            labeler, str(generated_row["worry"]), seed=candidate_seed + 2_000_000,
            max_retries=max_retries,
        )
        if understanding is None:
            append_jsonl(failure_path, {
                "sample_id": sample_id, "worry": generated_row["worry"],
                "labeling_validation": validation, "label_prompt_version": LABEL_PROMPT_VERSION,
                "updated_at": utc_now(),
            })
            print(f"[LABEL ERROR] {sample_id}", flush=True)
            continue
        labeled_row = {
            "sample_id": sample_id, "worry": generated_row["worry"], "understanding": understanding,
            "labeling_validation": validation, "label_model": label_model,
            "label_prompt_version": LABEL_PROMPT_VERSION, "schema_version": SCHEMA_VERSION,
        }
        combined = result_row(
            assignment, generated_row, labeled_row,
            generation_model=str(generated_row.get("generation_model", expected.get("generation_model") or "unknown")),
            label_model=label_model, seed=seed,
        )
        quality = quality_by_id[sample_id]
        combined.update({
            "source_sample_id": assignment.get("source_sample_id"),
            "candidate_index": candidate_index,
            "quality": quality.get("quality"),
            "quality_judge_model": quality.get("judge_model"),
            "label_prompt_version": LABEL_PROMPT_VERSION,
        })
        checkpoint_row = {"sample_id": sample_id, "labeled": labeled_row, "combined": combined}
        append_jsonl(checkpoint_path, checkpoint_row)
        checkpoint_by_id[sample_id] = checkpoint_row
        print(f"[LABEL {len(checkpoint_by_id)}/{len(generated)}] {sample_id}", flush=True)

    failures = read_jsonl(failure_path)
    statistics = _materialize(output, generated, checkpoint_by_id, failures, seed)
    complete = statistics["remaining_count"] == 0
    atomic_write_json(output / "manifest.json", {
        **expected,
        "status": "complete" if complete else "incomplete",
        "completed_at": utc_now() if complete else None,
        "labeled_count": statistics["labeled_count"],
    })
    from worry_generation.filter_primary_matches import export_dataset
    from worry_generation.render_review import write_review

    export_dataset(
        output,
        output / "strict_primary",
        seed,
        generation_dir=generation_dir,
    )
    write_review(output, generation_dir=generation_dir)
    print(f"[LABEL {'DONE' if complete else 'INCOMPLETE'}] labeled={statistics['labeled_count']} remaining={statistics['remaining_count']}", flush=True)
    return 0 if complete or max_samples is not None else 1


def main() -> int:
    args = parse_args()
    if not 1 <= args.max_label_retries <= 5:
        raise ValueError("max-label-retries must be between 1 and 5")
    if args.max_samples is not None and args.max_samples < 1:
        raise ValueError("max-samples must be positive")
    config = load_pipeline_config(args.config)
    label_config = model_config(config, "analysis", args.label_model)
    if args.backend:
        label_config["backend"] = args.backend
    return run_labeling(
        args.generation_dir, args.output_dir, create_text_generator(label_config),
        label_model=label_config["name_or_path"], max_retries=args.max_label_retries,
        max_samples=args.max_samples, resume=args.resume,
        legacy_checkpoint=args.import_legacy_checkpoint,
    )


if __name__ == "__main__":
    raise SystemExit(main())
