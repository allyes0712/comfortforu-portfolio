#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(FINETUNING_SRC))

from worry_model.migration_v2 import migrate_record


DEFAULT_ANALYSIS = AI_ROOT / 'data' / "processed" / "training_worries_4409.csv"
DEFAULT_ACTIONS = AI_ROOT / 'finetuning' / "5000_worry_action_only_labeled.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create v2 migration candidates without modifying or semantically relabeling v1 data."
    )
    parser.add_argument("--analysis-csv", type=Path, default=DEFAULT_ANALYSIS)
    parser.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    parser.add_argument('--output', type=Path, help='optional JSONL candidate output')
    parser.add_argument('--report', type=Path, help='optional JSON migration report')
    parser.add_argument('--limit', type=int, help="process only the first N rows")
    return parser.parse_args()


def load_analysis(path: Path) -> list[dict[str, Any]]:
    with path.open('r', encoding="utf-8-sig", newline='') as stream:
        return list(csv.DictReader(stream))


def load_json_or_jsonl(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding='utf-8').strip()
    if not text:
        return []
    if text.startswith('['):
        payload = json.loads(text)
        if not isinstance(payload, list):
            raise ValueError(f"Expected JSON array: {path}")
        return payload
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def main() -> int:
    args = parse_args()
    analysis = load_analysis(args.analysis_csv)
    actions = load_json_or_jsonl(args.actions)
    if len(analysis) != len(actions):
        raise ValueError(f"Row count mismatch: analysis={len(analysis)}, actions={len(actions)}")
    if args.limit is not None:
        if args.limit < 1:
            raise ValueError("--limit must be positive")
        analysis = analysis[:args.limit]
        actions = actions[:args.limit]

    candidates = [
        migrate_record(record, actions[index], source_index=index)
        for index, record in enumerate(analysis)
    ]
    unresolved = Counter(
        issue.split(':', 1)[0]
        for candidate in candidates
        for issue in candidate['migration']["unresolved"]
    )
    report = {
        "analysis_csv": str(args.analysis_csv.resolve()),
        "actions": str(args.actions.resolve()),
        "rows": len(candidates),
        "needs_relabel": sum(item['migration']["needs_relabel"] for item in candidates),
        "exact_worry_matches": sum(
            item['worry'] == (item['migration']['legacy']['action_worry'] or item['worry'])
            for item in candidates
        ),
        "unresolved_categories": dict(sorted(unresolved.items())),
        "output_written": bool(args.output),
    }

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('w', encoding='utf-8') as stream:
            for candidate in candidates:
                stream.write(json.dumps(candidate, ensure_ascii=False) + '\n')
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
