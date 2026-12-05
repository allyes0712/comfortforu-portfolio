#!/usr/bin/env python3
"""Compare assigned Situation targets with blind labels for a panel run."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
DEFAULT_RUN_DIR = (
    AI_ROOT
    / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare generation target Situations with blind extracted labels."
    )
    parser.add_argument('--run-dir', type=Path, default=DEFAULT_RUN_DIR)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument('--output-report', type=Path)
    return parser.parse_args()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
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


def latest_by_sample(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["sample_id"]): row for row in rows}


def label_pair(row: dict[str, Any]) -> tuple[str | None, str | None]:
    predicted = row.get("predicted_situation")
    if isinstance(predicted, dict):
        return predicted.get('primary'), predicted.get("secondary")
    return row.get("predicted_situation_primary"), row.get("predicted_situation_secondary")


def comparison(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    materialized = list(rows)
    primary_hits = 0
    inclusive_hits = 0
    primary_distribution: Counter[str] = Counter()
    confusion: Counter[tuple[str, str]] = Counter()
    for row in materialized:
        target = str(row["target_situation"])
        primary, secondary = label_pair(row)
        primary_text = str(primary) if primary is not None else '(null)'
        primary_distribution[primary_text] += 1
        confusion[(target, primary_text)] += 1
        primary_hits += primary == target
        inclusive_hits += primary == target or secondary == target
    count = len(materialized)
    return {
        'count': count,
        'primary_match_count': primary_hits,
        'primary_match_rate': primary_hits / count if count else None,
        "inclusive_match_count": inclusive_hits,
        "inclusive_match_rate": inclusive_hits / count if count else None,
        "predicted_primary_distribution": dict(sorted(primary_distribution.items())),
        "confusion": [
            {'target': target, 'predicted_primary': predicted, 'count': value}
            for (target, predicted), value in sorted(confusion.items())
        ],
    }


def build_analysis(run_dir: Path) -> dict[str, Any]:
    assignments = read_jsonl(run_dir / "personas.jsonl")
    results = read_jsonl(run_dir / "all_results.jsonl")
    attempts = read_jsonl(run_dir / "candidate_attempts.jsonl")
    failures = read_jsonl(run_dir / "failed_rows.jsonl")

    assignment_by_id = latest_by_sample(assignments)
    result_by_id = latest_by_sample(results)
    unresolved_ids = set(assignment_by_id) - set(result_by_id)
    final_rows = list(result_by_id.values())

    labeled_attempts: list[dict[str, Any]] = []
    first_labeled_by_id: dict[str, dict[str, Any]] = {}
    status_count: Counter[str] = Counter()
    for attempt in attempts:
        status_count[str(attempt.get("status") or 'UNKNOWN')] += 1
        primary, secondary = label_pair(attempt)
        if primary is None and secondary is None:
            continue
        enriched = dict(attempt)
        assignment = assignment_by_id.get(str(attempt["sample_id"]), {})
        enriched.setdefault("target_situation", assignment.get("target_situation"))
        labeled_attempts.append(enriched)
        first_labeled_by_id.setdefault(str(attempt["sample_id"]), enriched)

    situations = sorted({str(row["target_situation"]) for row in assignments})
    per_target: list[dict[str, Any]] = []
    for target in situations:
        requested_ids = {
            str(row["sample_id"])
            for row in assignments
            if row["target_situation"] == target
        }
        accepted = [
            row for row in final_rows if str(row["target_situation"]) == target
        ]
        accepted_comparison = comparison(accepted)
        per_target.append(
            {
                'target': target,
                "requested": len(requested_ids),
                'accepted': len(accepted),
                'completion_rate': len(accepted) / len(requested_ids) if requested_ids else None,
                "unresolved": len(requested_ids & unresolved_ids),
                'primary_match_count': accepted_comparison['primary_match_count'],
                'primary_match_rate': accepted_comparison['primary_match_rate'],
                "inclusive_match_count": accepted_comparison["inclusive_match_count"],
                "inclusive_match_rate": accepted_comparison["inclusive_match_rate"],
            }
        )

    primary_confusions = Counter()
    for row in final_rows:
        target = str(row["target_situation"])
        primary, _ = label_pair(row)
        if primary != target:
            primary_confusions[(target, str(primary))] += 1

    unresolved_by_target = Counter(
        str(assignment_by_id[sample_id]["target_situation"])
        for sample_id in unresolved_ids
    )
    failure_records_by_target = Counter(
        str(row.get("target_situation") or 'UNKNOWN') for row in failures
    )

    return {
        "run_dir": str(run_dir.resolve()),
        "requested_count": len(assignment_by_id),
        'accepted_count': len(result_by_id),
        'completion_rate': len(result_by_id) / len(assignment_by_id),
        "unresolved_count": len(unresolved_ids),
        "unresolved_by_target": dict(sorted(unresolved_by_target.items())),
        "failure_record_count": len(failures),
        "failure_records_by_target": dict(sorted(failure_records_by_target.items())),
        "attempt_status_count": dict(sorted(status_count.items())),
        'final_accepted': comparison(final_rows),
        "first_labeled_candidate": comparison(first_labeled_by_id.values()),
        "all_labeled_attempts": comparison(labeled_attempts),
        'per_target_final': per_target,
        "top_primary_confusions_final": [
            {'target': target, 'predicted_primary': predicted, 'count': count}
            for (target, predicted), count in primary_confusions.most_common(20)
        ],
    }


def rate(value: float | None) -> str:
    return '-' if value is None else f"{value:.2%}"


def build_report(analysis: dict[str, Any]) -> str:
    final = analysis['final_accepted']
    first = analysis["first_labeled_candidate"]
    all_attempts = analysis["all_labeled_attempts"]
    lines = [
        "# Persona 1,000 x Situation 13 label alignment",
        '',
        '## 요약',
        '',
        f"- 요청 셀: {analysis['requested_count']:,}",
        f"- 최종 채택 및 blind label 완료: {analysis['accepted_count']:,} "
        f"({rate(analysis['completion_rate'])})",
        f"- 미완료 셀: {analysis['unresolved_count']:,}",
        f"- 최종 primary 정확 일치: {final['primary_match_count']:,}/{final['count']:,} "
        f"({rate(final['primary_match_rate'])})",
        f"- 최종 primary/secondary 포함 일치: {final['inclusive_match_count']:,}/"
        f"{final['count']:,} ({rate(final['inclusive_match_rate'])})",
        '',
        "> 최종 데이터는 target이 blind label의 primary 또는 secondary에 있어야 채택되는 "
        "게이트를 거쳤다. 따라서 최종 inclusive 일치율 100%는 독립적인 생성 성능이 아니라 "
        "채택 조건의 결과다.",
        '',
        '## 필터 단계별 비교',
        '',
        "| population | N | primary 일치 | primary/secondary 포함 일치 |",
        '|---|---:|---:|---:|',
        f"| 처음으로 blind label까지 간 후보 | {first['count']:,} | "
        f"{rate(first['primary_match_rate'])} | {rate(first['inclusive_match_rate'])} |",
        f"| blind label을 받은 모든 후보 시도 | {all_attempts['count']:,} | "
        f"{rate(all_attempts['primary_match_rate'])} | {rate(all_attempts['inclusive_match_rate'])} |",
        f"| 최종 채택본 | {final['count']:,} | {rate(final['primary_match_rate'])} | "
        f"{rate(final['inclusive_match_rate'])} |",
        '',
        "품질 Judge에서 먼저 탈락한 후보는 blind label을 받지 않았으므로 위 두 후보 통계에도 "
        "포함되지 않는다.",
        '',
        '## Situation별 최종 결과',
        '',
        "| target | 요청 | 채택 | 완료율 | primary 일치 | secondary 포함 | 미완료 |",
        '|---|---:|---:|---:|---:|---:|---:|',
    ]
    for row in analysis['per_target_final']:
        lines.append(
            f"| {row['target']} | {row['requested']:,} | {row['accepted']:,} | "
            f"{rate(row['completion_rate'])} | {rate(row['primary_match_rate'])} | "
            f"{rate(row['inclusive_match_rate'])} | {row['unresolved']:,} |"
        )

    lines += [
        '',
        "## 주요 primary 혼동",
        '',
        "| 입력 target | 추출 primary | 건수 |",
        "|---|---|---:|",
    ]
    confusions = analysis["top_primary_confusions_final"]
    if confusions:
        for row in confusions:
            lines.append(
                f"| {row['target']} | {row['predicted_primary']} | {row['count']:,} |"
            )
    else:
        lines.append('| - | - | 0 |')

    lines += [
        '',
        "## 후보 처리 상태",
        '',
        "| 상태 | 시도 수 |",
        "|---|---:|",
    ]
    for status, count in analysis["attempt_status_count"].items():
        lines.append(f"| {status} | {count:,} |")
    lines.append('')
    return '\n'.join(lines)


def main() -> int:
    args = parse_args()
    run_dir = args.run_dir.resolve()
    output_json = (args.output_json or run_dir / "label_alignment.json").resolve()
    output_report = (args.output_report or run_dir / 'label_alignment_report.md').resolve()
    analysis = build_analysis(run_dir)
    output_json.write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    output_report.write_text(build_report(analysis), encoding='utf-8')
    final = analysis['final_accepted']
    print(
        f"[DONE] accepted={analysis['accepted_count']}/{analysis['requested_count']} "
        f"primary={final['primary_match_rate']:.4f} "
        f"inclusive={final['inclusive_match_rate']:.4f}",
        flush=True,
    )
    print(f"[REPORT] {output_report}", flush=True)
    print(f"[JSON] {output_json}", flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
