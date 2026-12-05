#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.error import HTTPError


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(FINETUNING_SRC))

from common.hf_inference import extract_json_object
from common.inference import create_text_generator
from common.model_registry import (
    DEFAULT_CONFIG,
    load_pipeline_config,
    model_config,
    resolve_config_path,
)
from run_nemotron_pilot import DATASET_ID, fetch_rows, normalize_worry, run_v2_task
from worry_model.pipeline import build_prompt
from worry_model.schema_v2 import (
    EMOTION_LABELS,
    SCHEMA_VERSION,
    SITUATION_DEFINITIONS,
    SITUATION_LABELS,
)


AGE_BANDS = ('19-29', '30-39', '40-49', '50-59', '60-69', '70+')
DEFAULT_PER_CELL = 100
DEFAULT_SEED = 3407
DEFAULT_RETRIES = 3
DEFAULT_SAVE_EVERY = 25
MAX_PER_CELL_WITHOUT_CONFIRMATION = 1000
ROWS_WINDOW_SIZE = 100
ROWS_REQUEST_INTERVAL_SECONDS = 2.5
PROMPT_VERSION = "nemotron_age_situation_balanced_v1"
STYLE_HINTS = (
    "짧은 메신저 말투로 1~2문장",
    "누군가에게 털어놓는 구어체로 2~3문장",
    "일기처럼 솔직하지만 과장하지 않은 3~4문장",
    "상담을 망설이다 적는 듯한 말투로 2~4문장",
    "핵심을 바로 말하는 자연스러운 1~3문장",
)
PERSONA_CONTEXT_FIELDS = (
    'age',
    "sex",
    'occupation',
    'family_type',
    "marital_status",
    'education_level',
    'province',
    "district",
)
PERSONA_TEXT_FIELDS = (
    "persona",
    "professional_persona",
    "family_persona",
    "hobbies_and_interests",
    "career_goals_and_ambitions",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an age-balanced x situation-balanced Nemotron worry corpus."
    )
    parser.add_argument(
        '--per-cell',
        type=int,
        help="samples per age-band x Situation cell (config default: worry_generation.per_cell)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="sampling and inference seed (config default: worry_generation.seed)",
    )
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--max-samples",
        type=int,
        help="Process at most this many pending rows in this invocation (smoke/debug).",
    )
    parser.add_argument('--model', help="legacy alias for --generation-model")
    parser.add_argument(
        '--backend',
        choices=("hf", "ollama"),
        help="override both generation and blind-label inference backends",
    )
    parser.add_argument('--generation-model')
    parser.add_argument('--label-model')
    parser.add_argument("--max-generation-retries", type=int)
    parser.add_argument("--max-label-retries", type=int)
    parser.add_argument("--save-every", type=int)
    parser.add_argument('--allow-large-run', action="store_true")
    return parser.parse_args()


def validate_scale(per_cell: int, allow_large_run: bool) -> None:
    if per_cell < 1:
        raise ValueError("per_cell must be positive")
    if per_cell > MAX_PER_CELL_WITHOUT_CONFIRMATION and not allow_large_run:
        raise ValueError(
            f"per_cell={per_cell} exceeds safety limit {MAX_PER_CELL_WITHOUT_CONFIRMATION}; "
            "pass --allow-large-run explicitly"
        )


def default_output_dir(per_cell: int, seed: int, *, output_root: Path | None = None) -> Path:
    root = output_root or (
        AI_ROOT / 'data' / 'generated' / "worries" / 'nemotron_balanced'
    )
    return root / f"age6_situation13_per{per_cell}_s{seed}"


def age_band(value: Any) -> str | None:
    try:
        age = int(value)
    except (TypeError, ValueError):
        return None
    if 19 <= age <= 29:
        return '19-29'
    if 30 <= age <= 39:
        return '30-39'
    if 40 <= age <= 49:
        return '40-49'
    if 50 <= age <= 59:
        return '50-59'
    if 60 <= age <= 69:
        return '60-69'
    if age >= 70:
        return '70+'
    return None


def _shorten(value: Any, limit: int = 260) -> str:
    text = ' '.join(str(value or '').split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + '…'


def compact_persona(item: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    used = {
        field: item[field]
        for field in (*PERSONA_CONTEXT_FIELDS, *PERSONA_TEXT_FIELDS)
        if item.get(field) not in (None, '')
    }
    facts = [
        f"연령: {used.get('age', '미상')}",
        f"성별: {used.get('sex', '미상')}",
        f"직업: {used.get('occupation', '미상')}",
        f"가족형태: {used.get('family_type', '미상')}",
        f"혼인상태: {used.get('marital_status', '미상')}",
        f"지역: {used.get('district') or used.get('province', '미상')}",
        f"학력: {used.get('education_level', '미상')}",
    ]
    labels = {
        "persona": '생활 맥락',
        "professional_persona": '일 맥락',
        "family_persona": '가족 맥락',
        "hobbies_and_interests": '관심사',
        "career_goals_and_ambitions": '목표',
    }
    sections = [' / '.join(facts)]
    for field in PERSONA_TEXT_FIELDS:
        if used.get(field):
            sections.append(f"{labels[field]}: {_shorten(used[field])}")
    return '\n'.join(sections), used


def _soft_diversity_order(rows: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    pool = list(rows)
    rng.shuffle(pool)
    ordered: list[dict[str, Any]] = []
    occupation_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    while pool:
        window = pool[: min(48, len(pool))]
        previous = ordered[-1] if ordered else {}

        def score(item: dict[str, Any]) -> tuple[float, float]:
            occupation = str(item.get('occupation') or 'unknown')
            family = str(item.get('family_type') or 'unknown')
            penalty = occupation_counts[occupation] * 0.15 + family_counts[family] * 0.05
            if occupation == str(previous.get('occupation') or ''):
                penalty += 20
            if family == str(previous.get('family_type') or ''):
                penalty += 3
            return penalty, rng.random()

        chosen = min(window, key=score)
        pool.remove(chosen)
        ordered.append(chosen)
        occupation_counts[str(chosen.get('occupation') or 'unknown')] += 1
        family_counts[str(chosen.get('family_type') or 'unknown')] += 1
    return ordered


def sample_personas_by_age_band(
    required_per_band: int,
    seed: int,
    *,
    fetcher: Callable[[int, int], dict[str, Any]] = fetch_rows,
    candidate_multiplier: float = 1.08,
    request_interval_seconds: float = ROWS_REQUEST_INTERVAL_SECONDS,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    rng = random.Random(seed)
    probe = fetcher(rng.randrange(10_000, 900_000), 1)
    total = int(probe["num_rows_total"])
    target_candidates = max(required_per_band, int(required_per_band * candidate_multiplier))
    buckets: dict[str, list[dict[str, Any]]] = {band: [] for band in AGE_BANDS}
    seen_uuid: set[str] = set()
    seen_starts: set[int] = set()
    request_count = 0
    max_requests = max(500, required_per_band * 8)

    while min(len(rows) for rows in buckets.values()) < target_candidates:
        if request_count >= max_requests:
            counts = {band: len(rows) for band, rows in buckets.items()}
            raise RuntimeError(f"Could not fill age-band persona pools: {counts}")
        start = rng.randrange(0, total - ROWS_WINDOW_SIZE)
        if start in seen_starts:
            continue
        seen_starts.add(start)
        error: Exception | None = None
        payload: dict[str, Any] | None = None
        if request_interval_seconds > 0:
            time.sleep(request_interval_seconds)
        for retry in range(6):
            try:
                payload = fetcher(start, ROWS_WINDOW_SIZE)
                error = None
                break
            except Exception as caught:
                error = caught
                rate_limited = isinstance(caught, HTTPError) and caught.code == 429
                wait_seconds = min(30, 10 * (retry + 1)) if rate_limited else 1 + retry
                print(
                    f"[SAMPLE RETRY {retry + 1}/6] offset={start} "
                    f"wait={wait_seconds}s error={caught}",
                    flush=True,
                )
                time.sleep(wait_seconds)
        if payload is None:
            raise RuntimeError(f"Rows API failed at offset {start}: {error}")
        request_count += 1
        for entry in payload.get("rows", []):
            raw = {"source_index": int(entry['row_idx']), **entry['row']}
            persona_id = str(raw.get('uuid') or '')
            band = age_band(raw.get('age'))
            if not persona_id or not band or persona_id in seen_uuid:
                continue
            if len(buckets[band]) >= target_candidates:
                continue
            seen_uuid.add(persona_id)
            buckets[band].append(raw)
        if request_count % 25 == 0:
            counts = ' '.join(f"{band}={len(buckets[band])}" for band in AGE_BANDS)
            print(f"[SAMPLE windows={request_count}] {counts}", flush=True)

    selected: dict[str, list[dict[str, Any]]] = {}
    for index, band in enumerate(AGE_BANDS):
        ordered = _soft_diversity_order(buckets[band], seed + index * 10_000)
        selected[band] = ordered[:required_per_band]
    selected_ids = [str(row['uuid']) for rows in selected.values() for row in rows]
    if len(selected_ids) != len(set(selected_ids)):
        raise RuntimeError("Persona UUID was reused across age bands")
    return selected, {
        "dataset": DATASET_ID,
        "total_rows": total,
        "window_size": ROWS_WINDOW_SIZE,
        "window_requests": request_count,
        "request_interval_seconds": request_interval_seconds,
        "candidate_count_by_age_band": {
            band: len(buckets[band]) for band in AGE_BANDS
        },
        "selected_count_by_age_band": {
            band: len(selected[band]) for band in AGE_BANDS
        },
        "sampling_axis": ['age_band'],
        "situation_assignment_after_sampling": True,
        "semantic_persona_matching": False,
    }


def build_assignments(
    selected: dict[str, list[dict[str, Any]]], per_cell: int, seed: int
) -> list[dict[str, Any]]:
    required_per_band = len(SITUATION_LABELS) * per_cell
    ordered_by_band: dict[str, list[dict[str, Any]]] = {}
    for age_index, band in enumerate(AGE_BANDS):
        rows = list(selected.get(band, []))
        if len(rows) != required_per_band:
            raise ValueError(
                f"Age band {band} needs {required_per_band} personas, got {len(rows)}"
            )
        random.Random(seed + age_index * 100_003).shuffle(rows)
        ordered_by_band[band] = rows

    assignments: list[dict[str, Any]] = []
    cursors = {band: 0 for band in AGE_BANDS}
    sequence = 0
    for repetition in range(per_cell):
        for age_index, band in enumerate(AGE_BANDS):
            for situation_index, situation in enumerate(SITUATION_LABELS):
                raw = ordered_by_band[band][cursors[band]]
                cursors[band] += 1
                persona_summary, used_fields = compact_persona(raw)
                style_rng = random.Random(seed + sequence * 1_000_003 + 73)
                assignments.append(
                    {
                        "sample_id": (
                            f"a{age_index + 1:02d}-s{situation_index + 1:02d}-"
                            f"{repetition + 1:04d}"
                        ),
                        "sequence": sequence,
                        "persona_id": str(raw['uuid']),
                        "source_index": int(raw["source_index"]),
                        'age': int(raw['age']),
                        'age_band': band,
                        "sex": raw.get("sex"),
                        'occupation': raw.get('occupation'),
                        'family_type': raw.get('family_type'),
                        "marital_status": raw.get("marital_status"),
                        'education_level': raw.get('education_level'),
                        'province': raw.get('province'),
                        "district": raw.get("district"),
                        "target_situation": situation,
                        "target_situation_definition": SITUATION_DEFINITIONS[situation],
                        "style_hint": style_rng.choice(STYLE_HINTS),
                        "persona_summary": persona_summary,
                        "used_fields": used_fields,
                    }
                )
                sequence += 1
    ids = [row["persona_id"] for row in assignments]
    if len(ids) != len(set(ids)):
        raise RuntimeError("A persona was assigned more than once in the same run")
    expected = per_cell * len(AGE_BANDS) * len(SITUATION_LABELS)
    counts = Counter((row['age_band'], row["target_situation"]) for row in assignments)
    if len(assignments) != expected or any(value != per_cell for value in counts.values()):
        raise RuntimeError("Age x situation cells are not balanced")
    return assignments


def generation_prompt(persona: dict[str, Any]) -> str:
    return f"""다음 합성 persona의 실제 설정과 목표 상황을 참고해 한국어 고민 하나를 작성하세요.

[목표 상황]
- 라벨: {persona['target_situation']}
- 정의: {persona['target_situation_definition']}

[Persona]
{persona['persona_summary']}

[문체]
{persona['style_hint']}

[작성 원칙]
- 목표 상황이 현재 고민의 가장 중심적인 문제여야 합니다.
- 라벨 이름이나 정의를 본문에 직접 쓰지 말고 구체적인 사건과 갈등으로 보여주세요.
- 목표 외의 독립적인 고민 축을 불필요하게 추가하지 마세요.
- persona 설정을 전부 재진술하지 말고 자연스럽게 연결되는 정보만 선택적으로 사용하세요.
- persona에 없는 배우자·자녀·직업·질병·사건을 기존 사실처럼 추가하지 마세요.
- 실제 사용자가 서비스에 입력할 법한 1인칭 문장으로 쓰고 해결책이나 상담 답변은 포함하지 마세요.
- 정서 상태를 미리 정해 맞추지 말고, 구체적인 상황에서 자연스럽게 드러나게 하세요.

[Demographic shortcut 금지]
- 지역만 보고 방언을 만들지 마세요.
- 나이만 보고 건강 문제를 만들지 마세요.
- 성별만 보고 연애·가족 문제를 만들지 마세요.
- 학력만 보고 경제 문제를 만들지 마세요.
- 직업만 보고 성격이나 정신 상태를 단정하지 마세요.
- 고령자라고 디지털 기기 사용에 어려움을 자동 부여하지 마세요.
- 젊은 사람이라고 취업·연애 고민을 기본값으로 선택하지 마세요.
- demographic attribute 자체를 문제의 원인으로 단정하지 마세요.

다음 JSON 하나만 출력하세요.
{{"worry": "자연스러운 한국어 고민"}}"""


def blind_understanding_prompt(worry: str) -> str:
    """Expose only the worry to the existing v2 Understanding prompt builder."""
    return build_prompt('v2', "understanding", worry)


def generate_worry(
    generator: Any, persona: dict[str, Any], *, seed: int, max_retries: int
) -> tuple[str | None, dict[str, Any]]:
    base_prompt = generation_prompt(persona)
    errors: list[str] = []
    for attempt in range(max_retries):
        prompt = base_prompt
        if errors:
            prompt += f"\n\n[이전 출력 오류]\n{errors[-1]}\n완결된 JSON 하나만 다시 출력하세요."
        try:
            raw = generator.generate(
                prompt,
                max_new_tokens=640,
                temperature=0.85,
                top_p=0.95,
                seed=seed + attempt,
            )
            worry = str(extract_json_object(raw).get('worry') or '').strip()
            if not worry:
                raise ValueError("worry is empty")
            return worry, {"valid": True, "attempts": attempt + 1, "errors": errors}
        except Exception as error:
            errors.append(str(error))
    return None, {"valid": False, "attempts": max_retries, "errors": errors}


def match_status(target: str, primary: str | None, secondary: str | None) -> dict[str, Any]:
    primary_match = primary == target
    inclusive_match = primary_match or secondary == target
    status = "KEEP" if primary_match else "BOUNDARY" if inclusive_match else "MISMATCH"
    return {
        'primary_match': primary_match,
        "inclusive_match": inclusive_match,
        "status": status,
    }


def _atomic_replace(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(text, encoding='utf-8')
    os.replace(temporary, path)


def atomic_write_json(path: Path, value: Any) -> None:
    _atomic_replace(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def atomic_write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    _atomic_replace(
        path,
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
    )


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(row, ensure_ascii=False) + '\n').encode('utf-8')
    descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY)
    try:
        os.write(descriptor, payload)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def read_jsonl(path: Path, *, repair_truncated_last_line: bool = True) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding='utf-8').splitlines()
    rows: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            is_last = index == len(lines) - 1
            if not (repair_truncated_last_line and is_last):
                raise
            atomic_write_jsonl(path, rows)
            break
        if not isinstance(value, dict):
            raise ValueError(f"JSONL row must be an object: {path}:{index + 1}")
        rows.append(value)
    return rows


def pending_assignments(
    assignments: list[dict[str, Any]],
    completed_ids: set[str],
    failed_ids: set[str],
) -> list[dict[str, Any]]:
    return [
        row
        for row in assignments
        if row["sample_id"] not in completed_ids and row["sample_id"] not in failed_ids
    ]


def _count(values: Iterable[Any]) -> dict[str, int]:
    return dict(sorted(Counter(str(value) for value in values).items()))


def build_statistics(
    assignments: list[dict[str, Any]],
    generated: list[dict[str, Any]],
    results: list[dict[str, Any]],
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    generated_by_id = {row["sample_id"]: row for row in generated}
    result_by_id = {row["sample_id"]: row for row in results}
    failed_ids = {row["sample_id"] for row in failures}
    target_stats: dict[str, Any] = {}
    for situation in SITUATION_LABELS:
        target_rows = [row for row in results if row["target_situation"] == situation]
        primary_hits = sum(row['primary_match'] for row in target_rows)
        inclusive_hits = sum(row["inclusive_match"] for row in target_rows)
        target_stats[situation] = {
            "requested": sum(row["target_situation"] == situation for row in assignments),
            "labeled": len(target_rows),
            "primary_hit": primary_hits,
            'primary_hit_rate': round(primary_hits / len(target_rows), 6) if target_rows else 0.0,
            "inclusive_hit": inclusive_hits,
            "inclusive_hit_rate": round(inclusive_hits / len(target_rows), 6) if target_rows else 0.0,
        }

    cell_stats: dict[str, Any] = {}
    for band in AGE_BANDS:
        cell_stats[band] = {}
        for situation in SITUATION_LABELS:
            requested = [
                row
                for row in assignments
                if row['age_band'] == band and row["target_situation"] == situation
            ]
            labeled = [
                row
                for row in results
                if row['age_band'] == band and row["target_situation"] == situation
            ]
            primary_hits = sum(row['primary_match'] for row in labeled)
            cell_stats[band][situation] = {
                "requested": len(requested),
                'generated': sum(row["sample_id"] in generated_by_id for row in requested),
                "labeled": len(labeled),
                "primary_hit": primary_hits,
                'primary_hit_rate': round(primary_hits / len(labeled), 6) if labeled else 0.0,
            }

    emotions = [row['emotion_primary'] for row in results]
    emotion_secondary = [row["emotion_secondary"] for row in results]
    target_emotion: dict[str, dict[str, int]] = {}
    for situation in SITUATION_LABELS:
        target_emotion[situation] = _count(
            row['emotion_primary'] for row in results if row["target_situation"] == situation
        )
    age_emotion: dict[str, dict[str, int]] = {}
    for band in AGE_BANDS:
        age_emotion[band] = _count(
            row['emotion_primary'] for row in results if row['age_band'] == band
        )

    worries = [row['worry'] for row in generated]
    normalized = [normalize_worry(worry) for worry in worries]
    exact_counts = Counter(worries)
    normalized_counts = Counter(normalized)
    primary_hits = sum(row['primary_match'] for row in results)
    inclusive_hits = sum(row["inclusive_match"] for row in results)
    return {
        "updated_at": utc_now(),
        'overall': {
            "requested_count": len(assignments),
            "generated_count": len(generated_by_id),
            "labeled_count": len(result_by_id),
            "failed_count": len(failed_ids),
            "primary_hit_count": primary_hits,
            'primary_hit_rate': round(primary_hits / len(results), 6) if results else 0.0,
            "inclusive_hit_count": inclusive_hits,
            "inclusive_hit_rate": round(inclusive_hits / len(results), 6) if results else 0.0,
        },
        "situation": {
            "target_count": _count(row["target_situation"] for row in assignments),
            "predicted_primary_count": _count(
                row["predicted_situation_primary"] for row in results
            ),
            "by_target": target_stats,
        },
        "age_x_situation": cell_stats,
        'emotion': {
            "primary_distribution": _count(emotions),
            "secondary_distribution": _count(
                value for value in emotion_secondary if value is not None
            ),
            "secondary_null_count": sum(value is None for value in emotion_secondary),
            "secondary_non_null_count": sum(value is not None for value in emotion_secondary),
            "secondary_null_rate": round(
                sum(value is None for value in emotion_secondary) / len(results), 6
            )
            if results
            else 0.0,
        },
        "emotion_x_target_situation": target_emotion,
        "emotion_x_age": age_emotion,
        "diversity": {
            "unique_worry_count": len(set(worries)),
            "exact_duplicate_excess_count": sum(
                count - 1 for count in exact_counts.values() if count > 1
            ),
            "normalized_unique_worry_count": len(set(normalized)),
            "normalized_duplicate_excess_count": sum(
                count - 1 for count in normalized_counts.values() if count > 1
            ),
            "style_distribution": _count(row["style_hint"] for row in assignments),
            "age_distribution": _count(row['age_band'] for row in assignments),
            "sex_distribution": _count(row.get("sex") for row in assignments),
            "occupation_distribution": _count(row.get('occupation') for row in assignments),
            "family_type_distribution": _count(row.get('family_type') for row in assignments),
        },
    }


def _write_csv_atomic(path: Path, columns: tuple[str, ...], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('w', encoding="utf-8-sig", newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def write_analysis_outputs(output_dir: Path, results: list[dict[str, Any]]) -> None:
    status_names = {
        "KEEP": "clean_primary_match.jsonl",
        "BOUNDARY": "boundary_results.jsonl",
        "MISMATCH": "mismatch_results.jsonl",
    }
    for status, filename in status_names.items():
        atomic_write_jsonl(
            output_dir / filename,
            (row for row in results if row["status"] == status),
        )
    emotion_columns = (
        "sample_id",
        'worry',
        'age_band',
        "target_situation",
        "predicted_situation_primary",
        "situation_primary_match",
        'emotion_primary',
        "emotion_secondary",
    )
    _write_csv_atomic(
        output_dir / "emotion_analysis.csv",
        emotion_columns,
        (
            {
                "sample_id": row["sample_id"],
                'worry': row['worry'],
                'age_band': row['age_band'],
                "target_situation": row["target_situation"],
                "predicted_situation_primary": row["predicted_situation_primary"],
                "situation_primary_match": row['primary_match'],
                'emotion_primary': row['emotion_primary'],
                "emotion_secondary": row["emotion_secondary"] or '',
            }
            for row in results
        ),
    )


def write_possible_duplicates(output_dir: Path, generated: list[dict[str, Any]]) -> None:
    exact: dict[str, list[str]] = defaultdict(list)
    normalized: dict[str, list[str]] = defaultdict(list)
    representative: dict[str, str] = {}
    for row in generated:
        worry = row['worry']
        exact[worry].append(row["sample_id"])
        key = normalize_worry(worry)
        normalized[key].append(row["sample_id"])
        representative.setdefault(key, worry)
    duplicate_rows: list[dict[str, Any]] = []
    for worry, ids in exact.items():
        if len(ids) > 1:
            duplicate_rows.append(
                {"kind": 'exact', "count": len(ids), "sample_ids": '|'.join(ids), "text": worry}
            )
    exact_sets = {tuple(sorted(ids)) for ids in exact.values() if len(ids) > 1}
    for key, ids in normalized.items():
        if len(ids) > 1 and tuple(sorted(ids)) not in exact_sets:
            duplicate_rows.append(
                {
                    "kind": 'normalized_exact',
                    "count": len(ids),
                    "sample_ids": '|'.join(ids),
                    "text": representative[key],
                }
            )
    _write_csv_atomic(
        output_dir / "possible_duplicates.csv",
        ("kind", "count", "sample_ids", "text"),
        duplicate_rows,
    )


def result_row(
    persona: dict[str, Any],
    generated: dict[str, Any],
    labeled: dict[str, Any],
    *,
    generation_model: str,
    label_model: str,
    seed: int,
) -> dict[str, Any]:
    understanding = labeled["understanding"]
    emotion = understanding['emotion']
    situation = understanding["situation"]
    status = match_status(
        persona["target_situation"], situation['primary'], situation["secondary"]
    )
    return {
        "sample_id": persona["sample_id"],
        "persona_id": persona["persona_id"],
        "source_index": persona["source_index"],
        'age': persona['age'],
        'age_band': persona['age_band'],
        "sex": persona.get("sex"),
        'occupation': persona.get('occupation'),
        'family_type': persona.get('family_type'),
        'province': persona.get('province'),
        "target_situation": persona["target_situation"],
        "target_situation_definition": persona["target_situation_definition"],
        "style_hint": persona["style_hint"],
        "persona_summary": persona["persona_summary"],
        'worry': generated['worry'],
        "summary": understanding["summary"],
        'emotion_primary': emotion['primary'],
        "emotion_secondary": emotion["secondary"],
        "predicted_situation_primary": situation['primary'],
        "predicted_situation_secondary": situation["secondary"],
        **status,
        "generation_attempts": generated['generation_validation']["attempts"],
        "labeling_attempts": labeled['labeling_validation']["attempts"],
        "generation_model": generation_model,
        "label_model": label_model,
        "prompt_version": PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "seed": seed,
    }


def update_checkpoint(
    output_dir: Path,
    assignments: list[dict[str, Any]],
    generated: list[dict[str, Any]],
    results: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    *,
    status: str,
    started_at: str,
) -> dict[str, Any]:
    statistics = build_statistics(assignments, generated, results, failures)
    atomic_write_json(output_dir / "statistics.json", statistics)
    write_analysis_outputs(output_dir, results)
    write_possible_duplicates(output_dir, generated)
    state = {
        "status": status,
        "started_at": started_at,
        "updated_at": utc_now(),
        **statistics['overall'],
    }
    atomic_write_json(output_dir / "generation_state.json", state)
    return statistics


def _run_config(
    *,
    per_cell: int,
    seed: int,
    generation_model: str,
    label_model: str,
    sampling: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "dataset": DATASET_ID,
        "age_bands": AGE_BANDS,
        "situations": SITUATION_LABELS,
        'per_cell': per_cell,
        "requested_count": len(AGE_BANDS) * len(SITUATION_LABELS) * per_cell,
        "seed": seed,
        "generation_model": generation_model,
        "label_model": label_model,
        "prompt_version": PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "emotion_is_generation_target": False,
        "intervention_enabled": False,
        "sampling": sampling,
        "inference_reproducibility": (
            "Persona assignment, style, IDs and request seeds are deterministic; backend/model "
            "runtime may still introduce nondeterminism."
        ),
    }


def _assert_resume_config(existing: dict[str, Any], expected: dict[str, Any]) -> None:
    keys = ('per_cell', "seed", "generation_model", "label_model", "prompt_version", "schema_version")
    mismatches = [key for key in keys if existing.get(key) != expected.get(key)]
    if mismatches:
        raise ValueError(f"Resume config mismatch: {', '.join(mismatches)}")


def main() -> int:
    args = parse_args()
    config = load_pipeline_config(args.config)
    settings = dict(config.get('worry_generation') or {})
    args.per_cell = int(
        args.per_cell if args.per_cell is not None else settings.get('per_cell', DEFAULT_PER_CELL)
    )
    args.seed = int(args.seed if args.seed is not None else settings.get("seed", DEFAULT_SEED))
    args.max_generation_retries = int(
        args.max_generation_retries
        if args.max_generation_retries is not None
        else settings.get("max_generation_retries", DEFAULT_RETRIES)
    )
    args.max_label_retries = int(
        args.max_label_retries
        if args.max_label_retries is not None
        else settings.get("max_label_retries", DEFAULT_RETRIES)
    )
    args.save_every = int(
        args.save_every
        if args.save_every is not None
        else settings.get("save_every", DEFAULT_SAVE_EVERY)
    )
    validate_scale(args.per_cell, args.allow_large_run)
    if args.max_samples is not None and args.max_samples < 1:
        raise ValueError("max_samples must be positive")
    if not 1 <= args.max_generation_retries <= 5 or not 1 <= args.max_label_retries <= 5:
        raise ValueError("retry limits must be between 1 and 5")
    if args.save_every < 1:
        raise ValueError("save_every must be positive")

    configured_root = settings.get('output_root')
    output_root = resolve_config_path(config, configured_root) if configured_root else None
    output_dir = (
        args.output_dir or default_output_dir(args.per_cell, args.seed, output_root=output_root)
    ).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(
        output_dir / "process.json",
        {
            "pid": os.getpid(),
            "status": "starting",
            "started_at": utc_now(),
            "command": sys.argv,
        },
    )
    generation_config = model_config(
        config, 'generation', args.generation_model or args.model
    )
    label_config = model_config(config, "analysis", args.label_model)
    if args.backend:
        generation_config['backend'] = args.backend
        label_config['backend'] = args.backend
    expected_config = _run_config(
        per_cell=args.per_cell,
        seed=args.seed,
        generation_model=generation_config['name_or_path'],
        label_model=label_config['name_or_path'],
        sampling=None,
    )

    run_config_path = output_dir / "run_config.json"
    personas_path = output_dir / "personas.jsonl"
    known_outputs = (
        run_config_path,
        personas_path,
        output_dir / "generated_worries.jsonl",
        output_dir / "labeled_understanding.jsonl",
        output_dir / "all_results.jsonl",
    )
    if not args.resume and any(path.exists() for path in known_outputs):
        raise FileExistsError(f"Run output exists; use --resume: {output_dir}")

    if args.resume and run_config_path.exists():
        existing_config = json.loads(run_config_path.read_text(encoding='utf-8'))
        _assert_resume_config(existing_config, expected_config)

    required_per_band = len(SITUATION_LABELS) * args.per_cell
    if personas_path.exists():
        assignments = read_jsonl(personas_path)
        expected_count = len(AGE_BANDS) * required_per_band
        if len(assignments) != expected_count:
            raise RuntimeError(
                f"Persona checkpoint count mismatch: {len(assignments)} != {expected_count}"
            )
        sampling = (
            json.loads(run_config_path.read_text(encoding='utf-8')).get("sampling")
            if run_config_path.exists()
            else None
        )
        print(f"[RESUME] loaded {len(assignments)} persona assignments", flush=True)
    else:
        print(
            f"[SAMPLE] need {required_per_band} unique personas per age band "
            f"({required_per_band * len(AGE_BANDS)} total)",
            flush=True,
        )
        selected, sampling = sample_personas_by_age_band(required_per_band, args.seed)
        assignments = build_assignments(selected, args.per_cell, args.seed)
        atomic_write_jsonl(personas_path, assignments)

    run_config = _run_config(
        per_cell=args.per_cell,
        seed=args.seed,
        generation_model=generation_config['name_or_path'],
        label_model=label_config['name_or_path'],
        sampling=sampling,
    )
    if run_config_path.exists():
        _assert_resume_config(json.loads(run_config_path.read_text(encoding='utf-8')), run_config)
    atomic_write_json(run_config_path, run_config)

    generated_path = output_dir / "generated_worries.jsonl"
    labeled_path = output_dir / "labeled_understanding.jsonl"
    results_path = output_dir / "all_results.jsonl"
    failures_path = output_dir / "failed_rows.jsonl"
    for path in (generated_path, labeled_path, results_path, failures_path):
        if not path.exists():
            atomic_write_jsonl(path, [])
    generated = read_jsonl(generated_path)
    labeled = read_jsonl(labeled_path)
    results = read_jsonl(results_path)
    failures = read_jsonl(failures_path)
    generated_by_id = {row["sample_id"]: row for row in generated}
    labeled_by_id = {row["sample_id"]: row for row in labeled}
    result_by_id = {row["sample_id"]: row for row in results}
    failed_ids = {row["sample_id"] for row in failures}
    pending = pending_assignments(assignments, set(result_by_id), failed_ids)
    if args.max_samples is not None:
        pending = pending[: args.max_samples]
    print(
        f"[START] requested={len(assignments)} completed={len(results)} failed={len(failed_ids)} "
        f"this_invocation={len(pending)}",
        flush=True,
    )

    generation_model = create_text_generator(generation_config)
    label_model = create_text_generator(label_config)
    started_at = utc_now()
    processed_this_invocation = 0
    interrupted = False
    try:
        for persona in pending:
            sample_id = persona["sample_id"]
            try:
                generated_row = generated_by_id.get(sample_id)
                if generated_row is None:
                    print(
                        f"[GENERATE {len(generated_by_id) + 1}/{len(assignments)}] "
                        f"{sample_id} {persona['age_band']} {persona['target_situation']}",
                        flush=True,
                    )
                    worry, generation_validation = generate_worry(
                        generation_model,
                        persona,
                        seed=args.seed + int(persona["sequence"]) * 100,
                        max_retries=args.max_generation_retries,
                    )
                    if worry is None:
                        failure = {
                            "sample_id": sample_id,
                            "stage": 'generation',
                            "validation": generation_validation,
                            "failed_at": utc_now(),
                        }
                        append_jsonl(failures_path, failure)
                        failures.append(failure)
                        failed_ids.add(sample_id)
                        processed_this_invocation += 1
                        atomic_write_json(
                            output_dir / "generation_state.json",
                            {
                                "status": 'running',
                                "started_at": started_at,
                                "updated_at": utc_now(),
                                "requested_count": len(assignments),
                                "generated_count": len(generated_by_id),
                                "labeled_count": len(result_by_id),
                                "failed_count": len(failed_ids),
                                "processed_this_invocation": processed_this_invocation,
                            },
                        )
                        continue
                    generated_row = {
                        "sample_id": sample_id,
                        "persona_id": persona["persona_id"],
                        'age_band': persona['age_band'],
                        "target_situation": persona["target_situation"],
                        "style_hint": persona["style_hint"],
                        'worry': worry,
                        'generation_validation': generation_validation,
                        "generation_model": generation_config['name_or_path'],
                        "prompt_version": PROMPT_VERSION,
                    }
                    append_jsonl(generated_path, generated_row)
                    generated.append(generated_row)
                    generated_by_id[sample_id] = generated_row

                labeled_row = labeled_by_id.get(sample_id)
                if labeled_row is None:
                    print(
                        f"[LABEL {len(labeled_by_id) + 1}/{len(assignments)}] {sample_id}",
                        flush=True,
                    )
                    understanding, labeling_validation = run_v2_task(
                        label_model,
                        task="understanding",
                        worry=generated_row['worry'],
                        understanding=None,
                        seed=args.seed + 1_000_000 + int(persona["sequence"]) * 100,
                        max_retries=args.max_label_retries,
                    )
                    if understanding is None:
                        failure = {
                            "sample_id": sample_id,
                            "stage": 'labeling',
                            "validation": labeling_validation,
                            "failed_at": utc_now(),
                        }
                        append_jsonl(failures_path, failure)
                        failures.append(failure)
                        failed_ids.add(sample_id)
                        processed_this_invocation += 1
                        atomic_write_json(
                            output_dir / "generation_state.json",
                            {
                                "status": 'running',
                                "started_at": started_at,
                                "updated_at": utc_now(),
                                "requested_count": len(assignments),
                                "generated_count": len(generated_by_id),
                                "labeled_count": len(result_by_id),
                                "failed_count": len(failed_ids),
                                "processed_this_invocation": processed_this_invocation,
                            },
                        )
                        continue
                    labeled_row = {
                        "sample_id": sample_id,
                        'worry': generated_row['worry'],
                        "understanding": understanding,
                        'labeling_validation': labeling_validation,
                        "label_model": label_config['name_or_path'],
                        "schema_version": SCHEMA_VERSION,
                    }
                    append_jsonl(labeled_path, labeled_row)
                    labeled.append(labeled_row)
                    labeled_by_id[sample_id] = labeled_row

                if sample_id not in result_by_id:
                    combined = result_row(
                        persona,
                        generated_row,
                        labeled_row,
                        generation_model=generation_config['name_or_path'],
                        label_model=label_config['name_or_path'],
                        seed=args.seed,
                    )
                    append_jsonl(results_path, combined)
                    results.append(combined)
                    result_by_id[sample_id] = combined
                processed_this_invocation += 1
            except Exception as error:
                failure = {
                    "sample_id": sample_id,
                    "stage": 'unexpected',
                    "error": str(error),
                    "failed_at": utc_now(),
                }
                append_jsonl(failures_path, failure)
                failures.append(failure)
                failed_ids.add(sample_id)
                processed_this_invocation += 1

            state_status = 'running'
            atomic_write_json(
                output_dir / "generation_state.json",
                {
                    "status": state_status,
                    "started_at": started_at,
                    "updated_at": utc_now(),
                    "requested_count": len(assignments),
                    "generated_count": len(generated_by_id),
                    "labeled_count": len(result_by_id),
                    "failed_count": len(failed_ids),
                    "processed_this_invocation": processed_this_invocation,
                },
            )
            if processed_this_invocation % args.save_every == 0:
                update_checkpoint(
                    output_dir,
                    assignments,
                    generated,
                    results,
                    failures,
                    status='running',
                    started_at=started_at,
                )
    except KeyboardInterrupt:
        interrupted = True
        print("[INTERRUPT] saving checkpoint", flush=True)

    remaining = pending_assignments(assignments, set(result_by_id), failed_ids)
    if interrupted:
        final_status = 'interrupted'
    elif remaining:
        final_status = "paused" if args.max_samples is not None else "completed_with_failures"
    else:
        final_status = 'completed' if not failed_ids else "completed_with_failures"
    statistics = update_checkpoint(
        output_dir,
        assignments,
        generated,
        results,
        failures,
        status=final_status,
        started_at=started_at,
    )
    print(
        f"[DONE] status={final_status} generated={len(generated_by_id)} "
        f"labeled={len(result_by_id)} failed={len(failed_ids)}",
        flush=True,
    )
    print(
        f"[MATCH] primary={statistics['overall']['primary_hit_rate']:.4f} "
        f"inclusive={statistics['overall']['inclusive_hit_rate']:.4f}",
        flush=True,
    )
    print(f"[OUTPUT] {output_dir}", flush=True)
    atomic_write_json(
        output_dir / "process.json",
        {
            "pid": os.getpid(),
            "status": final_status,
            "finished_at": utc_now(),
            "command": sys.argv,
        },
    )
    return 130 if interrupted else 0


if __name__ == '__main__':
    raise SystemExit(main())
