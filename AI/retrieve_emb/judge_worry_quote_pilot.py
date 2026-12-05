"""Judge a per-Worry Quote pilot with checkpoints and rank-yield statistics."""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.judge_quote_worry_pairs import (
    DEFAULT_CONFIG, PROMPT_VERSION, checkpoint_name, create_text_generator, judge_pair,
    load_pipeline_config, model_config, read_jsonl, utc_now, write_json, write_jsonl,
)
from retrieve.render_worry_judge_review import render as render_review
from retrieve_emb.build_worry_quote_pilot import DEFAULT_OUTPUT

DEFAULT_JUDGE = DEFAULT_OUTPUT.parent / "judged"


def validate_pairs(pairs: list[dict]) -> tuple[int, int]:
    if not pairs or len({row["pair_id"] for row in pairs}) != len(pairs):
        raise ValueError("Pilot pairs must be nonempty and have unique IDs")
    by_worry: dict[str, set[int]] = defaultdict(set)
    for row in pairs:
        by_worry[str(row["sample_id"])].add(int(row["rank"]))
    top_k = max(map(len, by_worry.values()))
    if any(ranks != set(range(1, top_k + 1)) for ranks in by_worry.values()):
        raise ValueError("Each Worry must have the same complete 1..top_k ranks")
    return len(by_worry), top_k


def materialize(output: Path, pairs: list[dict], top_k: int) -> dict:
    completed, failures = [], []
    for pair in pairs:
        path = output / "checkpoints" / checkpoint_name(pair["pair_id"])
        if not path.exists():
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        (completed if row.get("validation", {}).get("valid") else failures).append(row)
    completed.sort(key=lambda row: (str(row["sample_id"]), int(row["rank"])))
    approved = [row for row in completed if row["judgment"]["appropriate"]]
    write_jsonl(output / "all_judged_pairs.jsonl", completed)
    write_jsonl(output / "approved_pairs.jsonl", approved)
    write_jsonl(output / "failures.jsonl", failures)
    requested_worries = {str(row["sample_id"]) for row in pairs}
    rank_results = []
    for upper in (5, 10, 20, 30, 40, top_k):
        if upper > top_k or any(item["upper"] == upper for item in rank_results):
            continue
        completed_slice = [row for row in completed if row["rank"] <= upper]
        approved_slice = [row for row in approved if row["rank"] <= upper]
        rank_results.append({
            "upper": upper,
            "completed_pairs": len(completed_slice),
            "approved_pairs": len(approved_slice),
            "worries_with_approved_quote": len({str(row["sample_id"]) for row in approved_slice}),
        })
    stats = {
        "requested_worries": len(requested_worries),
        "requested_pairs": len(pairs),
        "completed_pairs": len(completed),
        "approved_pairs": len(approved),
        "failed_pairs": len(failures),
        "pending_pairs": len(pairs) - len(completed) - len(failures),
        "rank_yield": rank_results,
        "updated_at": utc_now(),
    }
    write_json(output / "statistics.json", stats)
    return stats


def run(
    input_path: Path = DEFAULT_OUTPUT,
    output: Path = DEFAULT_JUDGE,
    resume: bool = False,
    max_samples: int | None = None,
    prepare_only: bool = False,
) -> dict:
    if max_samples is not None and max_samples < 1:
        raise ValueError("max_samples must be positive")
    pairs = read_jsonl(input_path)
    worry_count, top_k = validate_pairs(pairs)
    config = load_pipeline_config(DEFAULT_CONFIG)
    judge_config = model_config(config, "analysis", None)
    contract = {
        "input": str(input_path.resolve()),
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "worry_count": worry_count, "pair_count": len(pairs), "top_k": top_k,
        "prompt_version": PROMPT_VERSION,
        "judge_model": judge_config["name_or_path"],
        "backend": judge_config.get("backend", "hf"), "seed": 3407,
    }
    config_path = output / "run_config.json"
    if resume:
        if not config_path.exists() or json.loads(config_path.read_text(encoding="utf-8"))["contract"] != contract:
            raise ValueError("Resume config does not match the pilot input and Judge")
    else:
        if output.exists() and any(output.iterdir()):
            raise FileExistsError(f"Output exists; use --resume: {output}")
        (output / "checkpoints").mkdir(parents=True, exist_ok=True)
        write_json(config_path, {"contract": contract, "created_at": utc_now()})
    completed_ids = set()
    for path in (output / "checkpoints").glob("*.json"):
        row = json.loads(path.read_text(encoding="utf-8"))
        if row.get("validation", {}).get("valid"):
            completed_ids.add(row["pair_id"])
    pending = [(index, pair) for index, pair in enumerate(pairs) if pair["pair_id"] not in completed_ids]
    if max_samples is not None:
        pending = pending[:max_samples]
    print(f"[START] worries={worry_count} pairs={len(pairs)} completed={len(completed_ids)} this_run={len(pending)}", flush=True)
    if not prepare_only:
        generator = create_text_generator(judge_config)
        for number, (index, pair) in enumerate(pending, 1):
            judgment, validation = judge_pair(
                generator, pair, seed=3407 + index * 100, max_retries=3,
            )
            row = {
                **pair, "judgment": judgment, "validation": validation,
                "judge_model": judge_config["name_or_path"],
                "prompt_version": PROMPT_VERSION, "judged_at": utc_now(),
            }
            write_json(output / "checkpoints" / checkpoint_name(pair["pair_id"]), row)
            if number % 10 == 0 or number == len(pending):
                print(f"[PROGRESS] {number}/{len(pending)} {pair['pair_id']}", flush=True)
    stats = materialize(output, pairs, top_k)
    if stats["completed_pairs"]:
        render_review(output)
    print(f"[DONE] completed={stats['completed_pairs']} failed={stats['failed_pairs']} pending={stats['pending_pairs']}", flush=True)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_JUDGE)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-samples", type=int)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    run(args.input, args.output_dir, args.resume, args.max_samples, args.prepare_only)
