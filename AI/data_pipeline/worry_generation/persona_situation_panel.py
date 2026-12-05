#!/usr/bin/env python3
"""Generate a quality-gated persona x all-Situation worry panel.

The default production contract is 1,000 personas x all 13 schema-v2
Situations. Every accepted row passes a persona-aware quality judge. Blind
labeling is a separate downstream stage under label_extraction.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
NEMOTRON_EXPERIMENTS = PIPELINE_ROOT / 'worry_generation' / 'nemotron_generation'
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(NEMOTRON_EXPERIMENTS))
sys.path.insert(0, str(PIPELINE_ROOT))

from common.hf_inference import extract_json_object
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
    utc_now,
)
from worry_model.schema_v2 import SCHEMA_VERSION, SITUATION_DEFINITIONS, SITUATION_LABELS


DEFAULT_INPUT = (
    AI_ROOT
    / "data/generated/worries/nemotron_balanced/age6_situation13_per100_s3407/all_results.jsonl"
)
DEFAULT_OUTPUT = (
    AI_ROOT
    / "data/generated/worries/persona_situation_panel/persona1000_situation13_s3407"
)
DEFAULT_PERSONAS = 1000
DEFAULT_SEED = 3407
SELECTION_FIELDS = ('age_band', 'occupation', 'family_type', "sex")
QUALITY_SCORE_FIELDS = (
    "persona_consistency",
    "persona_grounding",
    "target_situation_fidelity",
    "naturalness",
    "single_worry_focus",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate 1,000 personas x all 13 Situations with quality gates."
    )
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--column-map', type=Path, help='JSON mapping canonical fields to source columns')
    parser.add_argument('--id-prefix', default='', help='Dataset namespace for generated sample IDs')
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--num-personas", type=int, default=DEFAULT_PERSONAS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--generation-model')
    parser.add_argument('--judge-model')
    parser.add_argument('--backend', choices=("hf", "ollama"))
    parser.add_argument("--max-candidate-attempts", type=int, default=3)
    parser.add_argument("--max-generation-retries", type=int, default=3)
    parser.add_argument("--max-judge-retries", type=int, default=3)
    parser.add_argument("--max-samples", type=int)
    parser.add_argument('--prepare-only', action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--retry-failures",
        action="store_true",
        help="Retry terminal failures on a resumed run; successful rows always win.",
    )
    parser.add_argument(
        "--allow-more-than-1000-personas",
        action="store_true",
        help='Explicit confirmation required for a panel larger than the production default.',
    )
    return parser.parse_args()


def _norm(value: Any) -> str:
    return ' '.join(str(value or '').casefold().split())


def validate_source(rows: list[dict[str, Any]]) -> None:
    required = {
        "persona_id",
        "persona_summary",
        'age_band',
        'occupation',
        'family_type',
        "sex",
    }
    if not rows:
        raise ValueError("Input corpus is empty")
    for index, row in enumerate(rows, 1):
        missing = required - set(row)
        if missing:
            raise ValueError(f"Input row {index} is missing required fields: {sorted(missing)}")
        for field in ("persona_id", "persona_summary"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Input row {index} requires nonempty {field}")
    counts = Counter(str(row["persona_id"]) for row in rows)
    if any(count != 1 for count in counts.values()):
        raise ValueError("Input must contain exactly one row per persona")


def load_persona_source(path: Path, column_map: Path | None = None) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        if path.suffix.lower() == '.csv':
            rows = list(csv.DictReader(source))
        elif path.suffix.lower() == '.json':
            rows = json.load(source)
        else:
            rows = [json.loads(line) for line in source if line.strip()]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError('Persona input must contain objects')
    mapping = json.loads(column_map.read_text(encoding='utf-8-sig')) if column_map else {}
    if not isinstance(mapping, dict) or any(not isinstance(v, str) for v in mapping.values()):
        raise ValueError('column-map must map canonical names to source column names')
    normalized = []
    for row in rows:
        missing = set(mapping.values()) - set(row)
        if missing:
            raise ValueError(f'Mapped columns missing: {sorted(missing)}')
        value = {**row, **{key: row[column] for key, column in mapping.items()}}
        if value.get('persona_id') is not None and not isinstance(value['persona_id'], bool):
            value['persona_id'] = str(value['persona_id']).strip()
        # Demographic metadata is optional for externally supplied personas.
        for field in SELECTION_FIELDS:
            value.setdefault(field, '')
        normalized.append(value)
    validate_source(normalized)
    return normalized


def select_personas(
    rows: list[dict[str, Any]], count: int, seed: int
) -> list[dict[str, Any]]:
    """Select a reproducible, Situation-blind, softly diverse persona panel."""
    if not 1 <= count <= len(rows):
        raise ValueError("num-personas must be between 1 and the input row count")
    rng = random.Random(seed)
    ordered = list(rows)
    rng.shuffle(ordered)
    selected: list[dict[str, Any]] = []
    seen = {field: Counter() for field in SELECTION_FIELDS}
    while len(selected) < count:
        window = ordered[: min(512, len(ordered))]
        best = max(
            window,
            key=lambda row: (
                sum(
                    1.0 / (1 + seen[field][_norm(row.get(field))])
                    for field in SELECTION_FIELDS
                ),
                rng.random(),
            ),
        )
        ordered.remove(best)
        selected.append(best)
        for field in SELECTION_FIELDS:
            seen[field][_norm(best.get(field))] += 1
    return selected


def build_assignments(
    selected: list[dict[str, Any]], seed: int, id_prefix: str = ''
) -> list[dict[str, Any]]:
    assignments: list[dict[str, Any]] = []
    for persona_index, source in enumerate(selected, 1):
        for situation_index, situation in enumerate(SITUATION_LABELS, 1):
            sequence = len(assignments)
            style_rng = random.Random(seed + sequence * 1_000_003 + 73)
            assignments.append(
                {
                    "sample_id": f"{id_prefix}p{persona_index:04d}-s{situation_index:02d}",
                    "sequence": sequence,
                    "persona_id": str(source["persona_id"]),
                    "source_index": source.get("source_index"),
                    'age': source.get('age'),
                    'age_band': source.get('age_band'),
                    "sex": source.get("sex"),
                    'occupation': source.get('occupation'),
                    'family_type': source.get('family_type'),
                    "marital_status": source.get("marital_status"),
                    'education_level': source.get('education_level'),
                    'province': source.get('province'),
                    "district": source.get("district"),
                    "target_situation": situation,
                    "target_situation_definition": SITUATION_DEFINITIONS[situation],
                    "style_hint": style_rng.choice(STYLE_HINTS),
                    "persona_summary": source["persona_summary"],
                    "source_sample_id": source.get("sample_id"),
                }
            )
    expected = len(selected) * len(SITUATION_LABELS)
    if len(assignments) != expected:
        raise RuntimeError("Persona x Situation assignment count is invalid")
    for persona in selected:
        labels = Counter(
            row["target_situation"]
            for row in assignments
            if row["persona_id"] == str(persona["persona_id"])
        )
        if labels != Counter(SITUATION_LABELS):
            raise RuntimeError("A persona does not have exactly one row per Situation")
    return assignments


def quality_judge_prompt(assignment: dict[str, Any], worry: str) -> str:
    return f"""다음 합성 Persona와 목표 Situation으로 생성된 고민의 품질을 엄격하게 평가하세요.

[목표 Situation]
- 라벨: {assignment['target_situation']}
- 정의: {assignment['target_situation_definition']}

[Persona]
{assignment['persona_summary']}

[생성된 고민]
{worry}

[평가 기준]
- persona_consistency: Persona의 명시된 사실과 모순되지 않는가
- persona_grounding: 고민이 Persona의 구체적 맥락에 자연스럽게 연결되는가
- target_situation_fidelity: 목표 Situation이 고민의 중심인가
- naturalness: 실제 사용자가 입력할 법한 자연스러운 1인칭 한국어인가
- single_worry_focus: 서로 무관한 여러 고민을 억지로 섞지 않았는가
- unsupported_fact: Persona에 없는 배우자, 자녀, 질병, 직업, 과거 사건 등을 기존 사실처럼 단정했는가
- demographic_stereotype: 나이, 성별, 지역, 학력, 직업만으로 문제를 상투적으로 추론했는가

목표 Situation을 구체화하기 위해 이번에 새로 발생한 일상 사건을 추가하는 것은 허용합니다.
Persona와 양립하는 새 사건 자체를 unsupported fact로 판정하지 마세요. 다만 Persona에
없는 가족관계, 질병, 직업, 장기간의 과거 경험을 이미 확정된 전기적 사실처럼 만들거나
명시된 설정과 모순되게 만들면 unsupported_fact=true입니다.

점수는 0=실패, 1=사용 가능하지만 약함, 2=명확히 충족입니다.
overall_valid는 Persona와 모순되지 않고, 목표 Situation이 중심이며, 자연스러운 단일 고민일 때만 true입니다.

다음 JSON 하나만 출력하세요.
{{
  "persona_consistency": 0,
  "persona_grounding": 0,
  "target_situation_fidelity": 0,
  "naturalness": 0,
  "single_worry_focus": 0,
  "unsupported_fact": false,
  "demographic_stereotype": false,
  "overall_valid": false,
  "failure_reasons": [],
  "reason": ""
}}"""


def validate_quality_judgment(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["quality judgment must be an object"]
    errors: list[str] = []
    for field in QUALITY_SCORE_FIELDS:
        value = payload.get(field)
        if isinstance(value, bool) or value not in (0, 1, 2):
            errors.append(f"{field} must be 0, 1, or 2")
    for field in ("unsupported_fact", "demographic_stereotype", 'overall_valid'):
        if not isinstance(payload.get(field), bool):
            errors.append(f"{field} must be boolean")
    reasons = payload.get("failure_reasons")
    if not isinstance(reasons, list) or any(not isinstance(item, str) for item in reasons):
        errors.append("failure_reasons must be a string array")
    if not isinstance(payload.get("reason"), str) or not payload.get("reason", '').strip():
        errors.append("reason must be a non-empty string")
    return errors


def quality_passes(payload: dict[str, Any]) -> bool:
    return bool(
        payload.get('overall_valid') is True
        and payload.get("persona_consistency", 0) >= 1
        and payload.get("persona_grounding", 0) >= 1
        and payload.get("target_situation_fidelity") == 2
        and payload.get("naturalness", 0) >= 1
        and payload.get("single_worry_focus", 0) >= 1
        and payload.get("unsupported_fact") is False
        and payload.get("demographic_stereotype") is False
    )


def judge_quality(
    judge: Any,
    assignment: dict[str, Any],
    worry: str,
    *,
    seed: int,
    max_retries: int,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    base_prompt = quality_judge_prompt(assignment, worry)
    errors: list[str] = []
    for attempt in range(max_retries):
        prompt = base_prompt
        if errors:
            prompt += f"\n\n[이전 출력 오류]\n{errors[-1]}\n올바른 JSON 하나만 다시 출력하세요."
        try:
            raw = judge.generate(
                prompt,
                max_new_tokens=768,
                temperature=0.0,
                top_p=1.0,
                seed=seed + attempt,
            )
            payload = extract_json_object(raw)
            validation_errors = validate_quality_judgment(payload)
            if validation_errors:
                raise ValueError('; '.join(validation_errors))
            payload['accepted'] = quality_passes(payload)
            return payload, {
                "valid": True,
                "attempts": attempt + 1,
                "errors": errors,
            }
        except Exception as error:
            errors.append(str(error))
    return None, {"valid": False, "attempts": max_retries, "errors": errors}


def split_personas(
    persona_ids: list[str], seed: int
) -> dict[str, list[str]]:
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
    row_by_split: dict[str, list[dict[str, Any]]] = {}
    for name, persona_ids in splits.items():
        allowed = set(persona_ids)
        row_by_split[name] = [row for row in rows if str(row["persona_id"]) in allowed]
        atomic_write_jsonl(output / "splits" / f"{name}.jsonl", row_by_split[name])
    atomic_write_json(
        output / "splits" / "manifest.json",
        {
            "seed": seed,
            "strategy": "persona_grouped_80_10_10",
            "persona_count": {name: len(ids) for name, ids in splits.items()},
            "row_count": {name: len(values) for name, values in row_by_split.items()},
            "persona_ids": splits,
        },
    )


def _latest_by_sample(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["sample_id"]): row for row in rows}


def assert_resume_config(existing: dict[str, Any], expected: dict[str, Any]) -> None:
    keys = (
        "input",
        "num_personas",
        "seed",
        "generation_model",
        "judge_model",
        "schema_version",
        "source_sha256",
        "id_prefix",
        "generation_settings",
        "judge_settings",
        "generation_prompt_version",
        "situations",
    )
    mismatches = {
        key: {"existing": existing.get(key), "requested": expected.get(key)}
        for key in keys
        if existing.get(key) != expected.get(key)
    }
    if mismatches:
        raise ValueError(f"Resume configuration mismatch: {mismatches}")


def _statistics(
    assignments: list[dict[str, Any]],
    results: list[dict[str, Any]],
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    result_by_id = _latest_by_sample(results)
    unresolved_failures = {
        str(row["sample_id"])
        for row in failures
        if str(row["sample_id"]) not in result_by_id
    }
    completed = list(result_by_id.values())
    return {
        "requested_count": len(assignments),
        "completed_count": len(completed),
        "unresolved_failure_count": len(unresolved_failures),
        "persona_count": len({row["persona_id"] for row in completed}),
        "situation_distribution": dict(
            sorted(Counter(row["target_situation"] for row in completed).items())
        ),
        "updated_at": utc_now(),
    }


def main() -> int:
    args = parse_args()
    if args.num_personas > DEFAULT_PERSONAS and not args.allow_more_than_1000_personas:
        raise ValueError(
            "num-personas exceeds 1000; pass --allow-more-than-1000-personas explicitly"
        )
    if args.num_personas < 1:
        raise ValueError("num-personas must be positive")
    for name in (
        "max_candidate_attempts",
        "max_generation_retries",
        "max_judge_retries",
    ):
        if not 1 <= getattr(args, name) <= 5:
            raise ValueError(f"{name.replace('_', '-')} must be between 1 and 5")
    if args.max_samples is not None and args.max_samples < 1:
        raise ValueError("max-samples must be positive")

    config = load_pipeline_config(args.config)
    generation_config = model_config(config, 'generation', args.generation_model)
    judge_config = model_config(config, "analysis", args.judge_model)
    if args.backend:
        generation_config['backend'] = args.backend
        judge_config['backend'] = args.backend

    id_prefix = getattr(args, 'id_prefix', '')
    if any(not (char.isascii() and (char.isalnum() or char in '_-')) for char in id_prefix):
        raise ValueError('id-prefix must contain only ASCII letters, digits, _ or -')
    source_rows = load_persona_source(args.input.resolve(), getattr(args, 'column_map', None))
    validate_source(source_rows)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    selected_path = output / "selected_personas.json"
    assignments_path = output / "personas.jsonl"
    results_path = output / "generated_worries.jsonl"
    known_outputs = (selected_path, assignments_path, results_path)
    if not args.resume and any(path.exists() for path in known_outputs):
        raise FileExistsError(f"Output exists; use --resume: {output}")

    expected_run_config = {
        "input": str(args.input.resolve()),
        "source_sha256": hashlib.sha256(json.dumps(source_rows, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest(),
        "id_prefix": id_prefix,
        "generation_settings": generation_config,
        "judge_settings": judge_config,
        "source_row_count": len(source_rows),
        "num_personas": args.num_personas,
        "situations": list(SITUATION_LABELS),
        "requested_count": args.num_personas * len(SITUATION_LABELS),
        "seed": args.seed,
        "generation_model": generation_config['name_or_path'],
        "generation_prompt_version": PROMPT_VERSION,
        "judge_model": judge_config['name_or_path'],
        "selection_uses_target_situation": False,
        "quality_gate": "persona_quality",
        "schema_version": SCHEMA_VERSION,
    }

    if selected_path.exists():
        selected = json.loads(selected_path.read_text(encoding='utf-8'))
        assignments = read_jsonl(assignments_path)
        if len(selected) != args.num_personas:
            raise ValueError("Resume num-personas differs from selected_personas.json")
        run_config_path = output / "run_config.json"
        if not run_config_path.exists():
            raise FileNotFoundError(f"Resume config does not exist: {run_config_path}")
        existing_run_config = json.loads(run_config_path.read_text(encoding='utf-8'))
        if (
            existing_run_config.get("quality_gate")
            == "persona_quality_then_blind_situation"
            and "generation_prompt_version" not in existing_run_config
        ):
            existing_run_config["quality_gate"] = "persona_quality"
            existing_run_config["generation_prompt_version"] = PROMPT_VERSION
            atomic_write_json(run_config_path, existing_run_config)
        assert_resume_config(
            existing_run_config,
            expected_run_config,
        )
    else:
        selected = select_personas(source_rows, args.num_personas, args.seed)
        assignments = build_assignments(selected, args.seed, id_prefix)
        atomic_write_json(selected_path, selected)
        atomic_write_jsonl(assignments_path, assignments)
        for name in (
            "generated_worries.jsonl",
            "quality_judgments.jsonl",
            "candidate_attempts.jsonl",
            "failed_rows.jsonl",
        ):
            atomic_write_jsonl(output / name, [])
        atomic_write_json(output / "run_config.json", expected_run_config)

    if args.prepare_only:
        print(
            f"[PREPARED] personas={len(selected)} assignments={len(assignments)} output={output}",
            flush=True,
        )
        return 0

    results = read_jsonl(results_path)
    failures = read_jsonl(output / "failed_rows.jsonl")
    result_by_id = _latest_by_sample(results)
    failed_ids = {
        str(row["sample_id"])
        for row in failures
        if str(row["sample_id"]) not in result_by_id
    }
    blocked_ids = set() if args.retry_failures else failed_ids
    pending = [
        row
        for row in assignments
        if row["sample_id"] not in result_by_id and row["sample_id"] not in blocked_ids
    ]
    if args.max_samples is not None:
        pending = pending[: args.max_samples]
    print(
        f"[START] assignments={len(assignments)} completed={len(result_by_id)} "
        f"unresolved_failures={len(failed_ids)} this_invocation={len(pending)}",
        flush=True,
    )
    if not pending:
        statistics = _statistics(assignments, results, failures)
        atomic_write_json(output / "statistics.json", statistics)
        if len(result_by_id) == len(assignments):
            write_splits(output, list(result_by_id.values()), args.seed)
            return 0
        return 1

    generator = create_text_generator(generation_config)
    judge = create_text_generator(judge_config)

    for assignment in pending:
        sample_id = assignment["sample_id"]
        accepted = False
        terminal_errors: list[str] = []
        for candidate_index in range(1, args.max_candidate_attempts + 1):
            candidate_seed = (
                args.seed
                + int(assignment["sequence"]) * 10_000
                + candidate_index * 100
            )
            worry, generation_validation = generate_worry(
                generator,
                assignment,
                seed=candidate_seed,
                max_retries=args.max_generation_retries,
            )
            attempt_row: dict[str, Any] = {
                "sample_id": sample_id,
                "persona_id": assignment["persona_id"],
                "target_situation": assignment["target_situation"],
                'candidate_index': candidate_index,
                "seed": candidate_seed,
                "worry": worry,
                "generation_validation": generation_validation,
                "created_at": utc_now(),
            }
            if worry is None:
                attempt_row["status"] = "GENERATION_ERROR"
                terminal_errors.append('generation failed')
                append_jsonl(output / "candidate_attempts.jsonl", attempt_row)
                continue

            quality, quality_validation = judge_quality(
                judge,
                assignment,
                worry,
                seed=candidate_seed + 1_000_000,
                max_retries=args.max_judge_retries,
            )
            attempt_row['quality'] = quality
            attempt_row['quality_validation'] = quality_validation
            if quality is None or not quality.get('accepted'):
                attempt_row["status"] = "QUALITY_REJECT"
                terminal_errors.append(
                    'quality judge rejected: '
                    + ', '.join((quality or {}).get("failure_reasons", []))
                )
                append_jsonl(output / "candidate_attempts.jsonl", attempt_row)
                continue

            generated_row = {
                "sample_id": sample_id,
                "persona_id": assignment["persona_id"],
                'age_band': assignment['age_band'],
                "target_situation": assignment["target_situation"],
                "style_hint": assignment["style_hint"],
                "worry": worry,
                'candidate_index': candidate_index,
                "generation_validation": generation_validation,
                "generation_model": generation_config['name_or_path'],
                "prompt_version": PROMPT_VERSION,
            }
            quality_row = {
                "sample_id": sample_id,
                "worry": worry,
                'quality': quality,
                'quality_validation': quality_validation,
                "judge_model": judge_config['name_or_path'],
            }
            append_jsonl(output / "generated_worries.jsonl", generated_row)
            append_jsonl(output / "quality_judgments.jsonl", quality_row)
            attempt_row["status"] = "ACCEPTED"
            append_jsonl(output / "candidate_attempts.jsonl", attempt_row)
            results.append(generated_row)
            result_by_id[sample_id] = generated_row
            accepted = True
            print(
                f"[ACCEPT {len(result_by_id)}/{len(assignments)}] "
                f"{sample_id} attempt={candidate_index}",
                flush=True,
            )
            break

        if not accepted:
            failure = {
                "sample_id": sample_id,
                "persona_id": assignment["persona_id"],
                "target_situation": assignment["target_situation"],
                "stage": "candidate_exhausted",
                "attempts": args.max_candidate_attempts,
                "errors": terminal_errors,
                "failed_at": utc_now(),
            }
            append_jsonl(output / "failed_rows.jsonl", failure)
            failures.append(failure)
            print(f"[FAILED] {sample_id}: candidate attempts exhausted", flush=True)

        statistics = _statistics(assignments, results, failures)
        atomic_write_json(output / "generation_state.json", statistics)

    statistics = _statistics(assignments, results, failures)
    atomic_write_json(output / "statistics.json", statistics)
    if len(result_by_id) == len(assignments):
        write_splits(output, list(result_by_id.values()), args.seed)
        print(f"[DONE] completed={len(result_by_id)} output={output}", flush=True)
        return 0
    print(
        f"[INCOMPLETE] completed={len(result_by_id)} "
        f"unresolved={len(assignments) - len(result_by_id)} output={output}",
        flush=True,
    )
    return 0 if args.max_samples is not None else 1


if __name__ == '__main__':
    raise SystemExit(main())
