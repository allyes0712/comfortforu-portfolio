#!/usr/bin/env python3
"""Generate a 10-persona x 13-situation longitudinal-grouping source corpus.

The input balanced corpus assigns each persona only once.  This script fixes a
small, deterministic set of personas and expands each across every v2 situation.
The selected persona's existing row is reused; no source file is modified.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / "finetuning" / "src"
NEMOTRON_EXPERIMENTS = PIPELINE_ROOT / "worry_generation" / "nemotron_generation"
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(NEMOTRON_EXPERIMENTS))

from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from run_nemotron_balanced_generation import (
    PROMPT_VERSION,
    STYLE_HINTS,
    append_jsonl,
    atomic_write_json,
    atomic_write_jsonl,
    generate_worry,
    read_jsonl,
    result_row,
    utc_now,
)
from run_nemotron_pilot import run_v2_task
from worry_model.schema_v2 import SCHEMA_VERSION, SITUATION_DEFINITIONS, SITUATION_LABELS

DEFAULT_INPUT = (
    AI_ROOT
    / "data/generated/worries/nemotron_balanced/age6_situation13_per100_s3407/all_results.jsonl"
)
DEFAULT_OUTPUT = AI_ROOT / "data/experiments/nemotron_fixed_persona_10_situation13_s3407"
SELECTION_FIELDS = ("age_band", "occupation", "family_type", "sex")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate fixed personas x all 13 situations")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--num-personas", type=int, default=10)
    parser.add_argument("--seed", type=int, default=3407)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--generation-model", default="gemma4:26b")
    parser.add_argument("--label-model", default="gemma4:26b")
    parser.add_argument("--backend", choices=("hf", "ollama"), default="ollama")
    parser.add_argument("--max-generation-retries", type=int, default=3)
    parser.add_argument("--max-label-retries", type=int, default=3)
    parser.add_argument("--max-samples", type=int)
    parser.add_argument(
        "--prepare-only", action="store_true",
        help="Select personas and write the 130 assignments without calling a model.",
    )
    parser.add_argument("--resume", action="store_true")
    return parser.parse_args()


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def validate_source(rows: list[dict[str, Any]]) -> None:
    required = {"persona_id", "worry", "target_situation", "persona_summary"}
    if not rows:
        raise ValueError("Input corpus is empty")
    missing = required - set(rows[0])
    if missing:
        raise ValueError(f"Input is missing required fields: {sorted(missing)}")
    counts = Counter(str(row["persona_id"]) for row in rows)
    if any(count != 1 for count in counts.values()):
        raise ValueError("This bootstrap expects the balanced source's unique-persona layout")


def select_personas(rows: list[dict[str, Any]], count: int, seed: int) -> list[dict[str, Any]]:
    """Deterministic greedy diversity selection, blind to situation labels."""
    if not 1 <= count <= len(rows):
        raise ValueError("num-personas must be between 1 and the input row count")
    rng = random.Random(seed)
    ordered = list(rows)
    rng.shuffle(ordered)
    selected: list[dict[str, Any]] = []
    seen = {field: Counter() for field in SELECTION_FIELDS}
    while len(selected) < count:
        best_index = max(
            range(len(ordered)),
            key=lambda index: (
                sum(1.0 / (1 + seen[field][_norm(ordered[index].get(field))]) for field in SELECTION_FIELDS),
                -index,
            ),
        )
        row = ordered.pop(best_index)
        selected.append(row)
        for field in SELECTION_FIELDS:
            seen[field][_norm(row.get(field))] += 1
    return selected


def build_assignments(selected: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    assignments: list[dict[str, Any]] = []
    for persona_index, source in enumerate(selected, 1):
        for situation_index, situation in enumerate(SITUATION_LABELS, 1):
            assignments.append(
                {
                    "sample_id": f"p{persona_index:02d}-s{situation_index:02d}",
                    "sequence": len(assignments),
                    "persona_id": str(source["persona_id"]),
                    "source_index": source.get("source_index"),
                    "age": source.get("age"),
                    "age_band": source.get("age_band"),
                    "sex": source.get("sex"),
                    "occupation": source.get("occupation"),
                    "family_type": source.get("family_type"),
                    "province": source.get("province"),
                    "target_situation": situation,
                    "target_situation_definition": SITUATION_DEFINITIONS[situation],
                    "style_hint": STYLE_HINTS[random.Random(seed + len(assignments) * 1_000_003 + 73).randrange(len(STYLE_HINTS))],
                    "persona_summary": source["persona_summary"],
                    "source_sample_id": source.get("sample_id"),
                    "reuses_source_worry": situation == source["target_situation"],
                }
            )
    return assignments


def seed_existing_rows(
    output: Path, assignments: list[dict[str, Any]], selected: list[dict[str, Any]]
) -> None:
    by_persona = {str(row["persona_id"]): row for row in selected}
    generated, labeled, results = [], [], []
    for assignment in assignments:
        if not assignment["reuses_source_worry"]:
            continue
        source = by_persona[assignment["persona_id"]]
        generated.append({
            "sample_id": assignment["sample_id"], "persona_id": assignment["persona_id"],
            "age_band": assignment["age_band"], "target_situation": assignment["target_situation"],
            "style_hint": assignment["style_hint"], "worry": source["worry"],
            "generation_validation": {"valid": True, "attempts": 0, "errors": [], "reused": True},
            "generation_model": source.get("generation_model"), "prompt_version": source.get("prompt_version"),
        })
        understanding = {
            "summary": source.get("summary", ""),
            "emotion": {"primary": source.get("emotion_primary"), "secondary": source.get("emotion_secondary")},
            "situation": {"primary": source.get("predicted_situation_primary"), "secondary": source.get("predicted_situation_secondary")},
        }
        labeled.append({
            "sample_id": assignment["sample_id"], "worry": source["worry"], "understanding": understanding,
            "labeling_validation": {"valid": True, "attempts": 0, "errors": [], "reused": True},
            "label_model": source.get("label_model"), "schema_version": source.get("schema_version", SCHEMA_VERSION),
        })
        copied = dict(source)
        copied.update({"sample_id": assignment["sample_id"], "source_sample_id": source.get("sample_id"), "reused_source_worry": True})
        results.append(copied)
    atomic_write_jsonl(output / "generated_worries.jsonl", generated)
    atomic_write_jsonl(output / "labeled_understanding.jsonl", labeled)
    atomic_write_jsonl(output / "all_results.jsonl", results)
    atomic_write_jsonl(output / "failed_rows.jsonl", [])


def main() -> int:
    args = parse_args()
    if args.num_personas > 10:
        raise ValueError("Safety limit: this pilot must not exceed 10 personas")
    source_rows = read_jsonl(args.input.resolve())
    validate_source(source_rows)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    selected_path, assignments_path = output / "selected_personas.json", output / "personas.jsonl"
    known = (selected_path, assignments_path, output / "all_results.jsonl")
    if not args.resume and any(path.exists() for path in known):
        raise FileExistsError(f"Output exists; use --resume: {output}")

    if selected_path.exists():
        selected = json.loads(selected_path.read_text(encoding="utf-8"))
        assignments = read_jsonl(assignments_path)
        if len(selected) != args.num_personas:
            raise ValueError("Resume num-personas differs from selected_personas.json")
    else:
        selected = select_personas(source_rows, args.num_personas, args.seed)
        assignments = build_assignments(selected, args.seed)
        atomic_write_json(selected_path, selected)
        atomic_write_jsonl(assignments_path, assignments)
        seed_existing_rows(output, assignments, selected)
        atomic_write_json(output / "run_config.json", {
            "input": str(args.input.resolve()), "source_row_count": len(source_rows),
            "num_personas": args.num_personas, "situations": list(SITUATION_LABELS),
            "requested_count": len(assignments), "seed": args.seed,
            "generation_model": args.generation_model, "label_model": args.label_model,
            "selection_uses_target_situation": False, "reused_source_rows": args.num_personas,
        })

    generated = read_jsonl(output / "generated_worries.jsonl")
    labeled = read_jsonl(output / "labeled_understanding.jsonl")
    results = read_jsonl(output / "all_results.jsonl")
    failed = read_jsonl(output / "failed_rows.jsonl")
    generated_by_id = {row["sample_id"]: row for row in generated}
    labeled_by_id = {row["sample_id"]: row for row in labeled}
    result_ids = {row["sample_id"] for row in results}
    failed_ids = {row["sample_id"] for row in failed}
    pending = [row for row in assignments if row["sample_id"] not in result_ids | failed_ids]
    if args.max_samples is not None:
        pending = pending[:args.max_samples]
    print(f"[START] assignments={len(assignments)} reused={len(results)} pending={len(pending)}", flush=True)
    if args.prepare_only:
        print(f"[PREPARED] {output} (model calls skipped)", flush=True)
        return 0
    if not pending:
        return 0

    config = load_pipeline_config(args.config)
    generation_config = model_config(config, "generation", args.generation_model)
    label_config = model_config(config, "analysis", args.label_model)
    generation_config["backend"] = label_config["backend"] = args.backend
    generator = create_text_generator(generation_config)
    labeler = create_text_generator(label_config)
    for assignment in pending:
        sample_id = assignment["sample_id"]
        try:
            generated_row = generated_by_id.get(sample_id)
            if generated_row is None:
                worry, validation = generate_worry(generator, assignment, seed=args.seed + assignment["sequence"] * 100, max_retries=args.max_generation_retries)
                if worry is None:
                    raise RuntimeError(f"generation failed: {validation}")
                generated_row = {
                    "sample_id": sample_id, "persona_id": assignment["persona_id"], "age_band": assignment["age_band"],
                    "target_situation": assignment["target_situation"], "style_hint": assignment["style_hint"], "worry": worry,
                    "generation_validation": validation, "generation_model": args.generation_model, "prompt_version": PROMPT_VERSION,
                }
                append_jsonl(output / "generated_worries.jsonl", generated_row); generated_by_id[sample_id] = generated_row
            labeled_row = labeled_by_id.get(sample_id)
            if labeled_row is None:
                understanding, validation = run_v2_task(labeler, task="understanding", worry=generated_row["worry"], understanding=None, seed=args.seed + 1_000_000 + assignment["sequence"] * 100, max_retries=args.max_label_retries)
                if understanding is None:
                    raise RuntimeError(f"labeling failed: {validation}")
                labeled_row = {"sample_id": sample_id, "worry": generated_row["worry"], "understanding": understanding, "labeling_validation": validation, "label_model": args.label_model, "schema_version": SCHEMA_VERSION}
                append_jsonl(output / "labeled_understanding.jsonl", labeled_row); labeled_by_id[sample_id] = labeled_row
            combined = result_row(assignment, generated_row, labeled_row, generation_model=args.generation_model, label_model=args.label_model, seed=args.seed)
            combined["source_sample_id"] = assignment["source_sample_id"]
            combined["reused_source_worry"] = False
            append_jsonl(output / "all_results.jsonl", combined); result_ids.add(sample_id)
            print(f"[DONE {len(result_ids)}/{len(assignments)}] {sample_id}", flush=True)
        except Exception as error:
            failure = {"sample_id": sample_id, "stage": "generation_or_labeling", "error": str(error), "failed_at": utc_now()}
            append_jsonl(output / "failed_rows.jsonl", failure); failed_ids.add(sample_id)
            print(f"[FAILED] {sample_id}: {error}", flush=True)

    final_results = read_jsonl(output / "all_results.jsonl")
    counts = Counter(row["persona_id"] for row in final_results)
    atomic_write_json(output / "statistics.json", {
        "requested_count": len(assignments), "completed_count": len(final_results), "failed_count": len(failed_ids),
        "persona_count": len(counts), "worries_per_persona": dict(sorted(counts.items())),
        "situation_distribution": dict(sorted(Counter(row["target_situation"] for row in final_results).items())),
        "updated_at": utc_now(),
    })
    return 0 if len(final_results) == len(assignments) else 1


if __name__ == "__main__":
    raise SystemExit(main())
