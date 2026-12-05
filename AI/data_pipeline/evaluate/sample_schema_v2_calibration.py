#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(FINETUNING_SRC))

from worry_model.migration_v2 import normalize_situation, normalize_support_strategy
from worry_model.schema import normalize_record


DEFAULT_INPUT = AI_ROOT / 'data' / "processed" / "training_worries_4409.csv"

EMOTION_BOUNDARIES = (
    ("자책", "죄책감"),
    ("자책", "수치심"),
    ("무기력", "좌절"),
    ("무기력", "권태"),
    ("슬픔", "허무"),
    ("불안", "압박감"),
)

SITUATION_BOUNDARIES = (
    ("실패/미달", "과업/성취"),
    ("과업/성취", "슬럼프/번아웃"),
    ("자아", "과업/성취"),
    ("자아", "도전/변화"),
)

SUPPORT_BOUNDARIES = (
    ("EMOTIONAL_VALIDATION", "SELF_ACCEPTANCE", ("감정", "괜찮", "이해", "자신", "부족")),
    ("SELF_ACCEPTANCE", "PSYCHOLOGICAL_RELIEF", ("부담", "압박", "책임", "완벽", "죄책", "지쳤")),
    ("PERSPECTIVE_SHIFT", "GROUNDING_GUIDANCE", ("현실", "기준", "선택", "판단", "어떻게", "모르")),
    ("HOPE_MOTIVATION", "PERSPECTIVE_SHIFT", ("미래", "희망", "가능", "도전", "변화", "앞으로", "실패")),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sample boundary-focused v2 calibration candidates.")
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--count', type=int, default=400)
    parser.add_argument("--seed", type=int, default=3407)
    return parser.parse_args()


def boundary_reasons(record: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    emotion = set(record['emotion'])
    situation = {normalize_situation(value) for value in record["situation"]}
    text = f"{record['worry']} {record['case']}"
    strategy = normalize_support_strategy(record["solution"])

    for left, right in EMOTION_BOUNDARIES:
        if {left, right}.issubset(emotion):
            reasons.append(f"emotion_boundary:{left}|{right}")
    for left, right in SITUATION_BOUNDARIES:
        if {left, right}.issubset(situation):
            reasons.append(f"situation_boundary:{left}|{right}")
    for left, right, keywords in SUPPORT_BOUNDARIES:
        if strategy in {left, right} and any(keyword in text for keyword in keywords):
            reasons.append(f"support_boundary:{left}|{right}")
    return reasons


def select_candidates(records: list[dict[str, Any]], count: int, seed: int) -> list[dict[str, Any]]:
    if not 300 <= count <= 500:
        raise ValueError("--count must be between 300 and 500")
    rng = random.Random(seed)
    candidates: list[dict[str, Any]] = []
    reason_buckets: dict[str, list[int]] = defaultdict(list)
    reasons_by_index: dict[int, list[str]] = {}
    for index, record in enumerate(records):
        reasons = boundary_reasons(record)
        if reasons:
            reasons_by_index[index] = reasons
            for reason in reasons:
                reason_buckets[reason].append(index)
    for indices in reason_buckets.values():
        rng.shuffle(indices)

    selected: set[int] = set()
    ordered_reasons = sorted(reason_buckets)
    while len(selected) < count:
        progress = False
        for reason in ordered_reasons:
            bucket = reason_buckets[reason]
            while bucket and bucket[-1] in selected:
                bucket.pop()
            if bucket:
                selected.add(bucket.pop())
                progress = True
                if len(selected) == count:
                    break
        if not progress:
            break

    if len(selected) < count:
        remaining = [index for index in range(len(records)) if index not in selected]
        rng.shuffle(remaining)
        for index in remaining[:count - len(selected)]:
            selected.add(index)
            reasons_by_index[index] = [
                f"distribution_fill:{normalize_support_strategy(records[index]['solution']) or 'UNRESOLVED'}"
            ]

    for index in sorted(selected):
        record = records[index]
        candidates.append({
            "source_index": index,
            'worry': record['worry'],
            "legacy_case": record["case"],
            "legacy_emotion": json.dumps(record['emotion'], ensure_ascii=False),
            "legacy_situation": json.dumps(record["situation"], ensure_ascii=False),
            "legacy_solution": record["solution"],
            "mapped_support_strategy": normalize_support_strategy(record["solution"]) or 'UNRESOLVED',
            "legacy_behavior": record['behavior'],
            "selection_reason": ';'.join(reasons_by_index[index]),
            "needs_primary_review": len(record['emotion']) > 1 or len(record["situation"]) > 1,
        })
    return candidates


def main() -> int:
    args = parse_args()
    with args.input.open('r', encoding="utf-8-sig", newline='') as stream:
        records = [normalize_record(row) for row in csv.DictReader(stream)]
    candidates = select_candidates(records, args.count, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding="utf-8-sig", newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(candidates[0]))
        writer.writeheader()
        writer.writerows(candidates)

    reason_counts = Counter(
        reason
        for row in candidates
        for reason in row["selection_reason"].split(';')
        if reason
    )
    report = {
        "input_rows": len(records),
        "candidate_count": len(candidates),
        "seed": args.seed,
        "reason_counts": dict(sorted(reason_counts.items())),
        "needs_primary_review": sum(row["needs_primary_review"] for row in candidates),
        "output": str(args.output.resolve()),
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
