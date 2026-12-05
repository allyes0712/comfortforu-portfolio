#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(FINETUNING_SRC))

from worry_model.migration_v2 import normalize_action_target, normalize_situation, normalize_support_strategy
from worry_model.schema import normalize_record, parse_list


DEFAULT_ANALYSIS = AI_ROOT / 'data' / "processed" / "training_worries_4409.csv"
DEFAULT_ACTIONS = AI_ROOT / 'finetuning' / "5000_worry_action_only_labeled.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze v1 data and deterministic v2 migration state.")
    parser.add_argument("--analysis-csv", type=Path, default=DEFAULT_ANALYSIS)
    parser.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    parser.add_argument('--output', type=Path)
    return parser.parse_args()


def _distribution(values: Iterable[Any]) -> dict[str, int]:
    return dict(sorted(Counter(str(value) for value in values).items(), key=lambda item: (-item[1], item[0])))


def _size_summary(values: list[list[str]]) -> dict[str, Any]:
    counts = Counter(len(value) for value in values)
    total = len(values)
    return {
        "counts": {str(key): counts[key] for key in sorted(counts)},
        "percent": {str(key): round(100 * counts[key] / total, 4) for key in sorted(counts)},
    }


def _association(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    pairs = [(str(left), str(right)) for left, right in pairs if left and right]
    if not pairs:
        return {"n": 0, "cramers_v": None, "normalized_mutual_information": None, "contingency": {}}
    table: dict[str, Counter[str]] = defaultdict(Counter)
    left_counts: Counter[str] = Counter()
    right_counts: Counter[str] = Counter()
    for left, right in pairs:
        table[left][right] += 1
        left_counts[left] += 1
        right_counts[right] += 1
    n = len(pairs)
    chi2 = 0.0
    mutual_information = 0.0
    for left, row_count in left_counts.items():
        for right, column_count in right_counts.items():
            observed = table[left][right]
            expected = row_count * column_count / n
            if expected:
                chi2 += (observed - expected) ** 2 / expected
            if observed:
                probability = observed / n
                mutual_information += probability * math.log(
                    probability / ((row_count / n) * (column_count / n))
                )
    left_entropy = -sum((count / n) * math.log(count / n) for count in left_counts.values())
    right_entropy = -sum((count / n) * math.log(count / n) for count in right_counts.values())
    denominator = (left_entropy + right_entropy) / 2
    min_dimension = min(len(left_counts) - 1, len(right_counts) - 1)
    cramers_v = math.sqrt(chi2 / (n * min_dimension)) if min_dimension > 0 else 0.0
    nmi = mutual_information / denominator if denominator > 0 else 0.0
    return {
        "n": n,
        "cramers_v": round(cramers_v, 6),
        "normalized_mutual_information": round(nmi, 6),
        "contingency": {
            left: {right: table[left][right] for right in sorted(table[left])}
            for left in sorted(table)
        },
    }


def _legacy_mode(action: dict[str, Any]) -> str:
    return str(action.get('mode', action.get('action')) or '').strip()


def build_report(analysis_rows: list[dict[str, Any]], action_rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(analysis_rows) != len(action_rows):
        raise ValueError(f"Row count mismatch: analysis={len(analysis_rows)}, actions={len(action_rows)}")
    records = [normalize_record(row) for row in analysis_rows]

    emotion_values = [record['emotion'] for record in records]
    situation_v1_values = [record["situation"] for record in records]
    situation_v2_values = [[normalize_situation(value) for value in values] for values in situation_v1_values]
    mapped_support = [normalize_support_strategy(record["solution"]) or 'UNRESOLVED' for record in records]

    actions_per_sample: list[int] = []
    modes: list[str] = []
    targets_before: list[str] = []
    targets_after: list[str] = []
    unresolved_targets: Counter[str] = Counter()
    mode_behavior_pairs: list[tuple[str, str]] = []
    mode_target_pairs: list[tuple[str, str]] = []
    action_key_usage: Counter[str] = Counter()

    for record, action_row in zip(records, action_rows):
        actions = action_row.get('output', {}).get("actions", [])
        if not isinstance(actions, list):
            actions = []
        actions_per_sample.append(len(actions))
        for action in actions:
            if not isinstance(action, dict):
                continue
            if 'mode' in action:
                action_key_usage['mode'] += 1
            if 'action' in action:
                action_key_usage['action'] += 1
            mode = _legacy_mode(action) or 'MISSING'
            target_before = str(action.get('target') or '').strip() or 'MISSING'
            target_after, issue = normalize_action_target(target_before)
            normalized_target = target_after or f"UNRESOLVED:{target_before}"
            if issue:
                unresolved_targets[target_before] += 1
            modes.append(mode)
            targets_before.append(target_before)
            targets_after.append(normalized_target)
            mode_behavior_pairs.append((mode, record['behavior']))
            mode_target_pairs.append((mode, normalized_target))

    exact_worry_matches = 0
    aligned_label_matches = 0
    for record, action_row in zip(records, action_rows):
        action_input = action_row.get('input', {})
        if str(action_input.get('worry') or '').strip() == record['worry']:
            exact_worry_matches += 1
        if (
            parse_list(action_input.get('emotion')) == record['emotion']
            and parse_list(action_input.get("situation")) == record["situation"]
        ):
            aligned_label_matches += 1

    support_behavior_pairs = [(mapped, record['behavior']) for mapped, record in zip(mapped_support, records)]
    return {
        "source": {
            "analysis_rows": len(records),
            "action_rows": len(action_rows),
            "exact_worry_matches_by_index": exact_worry_matches,
            "worry_text_differences_by_index": len(records) - exact_worry_matches,
            "emotion_situation_matches_by_index": aligned_label_matches,
        },
        'emotion': {
            "v1_label_count": _distribution(value for values in emotion_values for value in values),
            "labels_per_sample": _size_summary(emotion_values),
            "migrated_primary_distribution": _distribution(values[0] for values in emotion_values if values),
            "migrated_secondary_distribution": _distribution(values[1] for values in emotion_values if len(values) > 1),
            "ordered_double_labels_needing_primary_review": sum(len(values) > 1 for values in emotion_values),
        },
        "situation": {
            "v1_label_count": _distribution(value for values in situation_v1_values for value in values),
            "v2_renamed_label_count": _distribution(value for values in situation_v2_values for value in values),
            "labels_per_sample": _size_summary(situation_v1_values),
            "migrated_primary_distribution": _distribution(values[0] for values in situation_v2_values if values),
            "migrated_secondary_distribution": _distribution(values[1] for values in situation_v2_values if len(values) > 1),
            "ordered_double_labels_needing_primary_review": sum(len(values) > 1 for values in situation_v2_values),
        },
        "support_strategy": {
            "v1_9_class_distribution": _distribution(record["solution"] for record in records),
            "v2_7_class_mapped_distribution": _distribution(mapped_support),
            "unresolved_count": sum(value == 'UNRESOLVED' for value in mapped_support),
        },
        'behavior': {
            "legacy_global_distribution": _distribution(record['behavior'] for record in records),
            "migration_policy": 'metadata_only_not_copied_to_action_direction',
        },
        'action': {
            "field_name_usage": dict(sorted(action_key_usage.items())),
            "mode_distribution": _distribution(modes),
            "target_distribution_before": _distribution(targets_before),
            "target_distribution_after": _distribution(targets_after),
            "actions_per_sample": _size_summary([['action'] * size for size in actions_per_sample]),
            "total_actions": len(modes),
            "unresolved_target_count": sum(unresolved_targets.values()),
            "unresolved_targets": dict(sorted(unresolved_targets.items())),
            "direction_migration": {
                "resolved": 0,
                "needs_relabel": len(modes),
                "reason": "legacy SUPPORT/RESTRICT and global behavior are not deterministic action directions",
            },
        },
        "dependencies": {
            "support_strategy_v2_x_global_behavior": _association(support_behavior_pairs),
            "action_mode_x_global_behavior": _association(mode_behavior_pairs),
            "action_mode_x_normalized_target": _association(mode_target_pairs),
        },
    }


def main() -> int:
    args = parse_args()
    with args.analysis_csv.open('r', encoding="utf-8-sig", newline='') as stream:
        analysis_rows = list(csv.DictReader(stream))
    action_rows = json.loads(args.actions.read_text(encoding='utf-8'))
    if not isinstance(action_rows, list):
        raise ValueError("Action dataset must be a JSON array")
    report = build_report(analysis_rows, action_rows)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
