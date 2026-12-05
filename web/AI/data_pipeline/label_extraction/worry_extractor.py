#!/usr/bin/env python3
'Model invocation, retry, parsing, and validation for schema-v2 labels.'
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable


AI_ROOT = Path(__file__).resolve().parents[2]
FINETUNING_SRC = AI_ROOT / 'finetuning' / 'src'
sys.path.insert(0, str(FINETUNING_SRC))

from worry_model.schema_v2 import (
    EMOTION_LABELS,
    SITUATION_LABELS,
    parse_json_response,
    validate_understanding,
)

from .worry_prompts import (
    emotion_user_content,
    intervention_user_content,
    situation_user_content,
    summary_user_content,
    understanding_user_content,
)


def _json_object(response: str) -> tuple[dict[str, Any] | None, list[str]]:
    start = response.find('{')
    if start < 0:
        return None, ['JSON object not found']
    depth = 0
    in_string = False
    escaped = False
    block = ''
    for index in range(start, len(response)):
        character = response[index]
        if escaped:
            escaped = False
            continue
        if character == '\\' and in_string:
            escaped = True
            continue
        if character == '"':
            in_string = not in_string
        elif not in_string and character == '{':
            depth += 1
        elif not in_string and character == '}':
            depth -= 1
            if depth == 0:
                block = response[start : index + 1]
                break
    if not block:
        return None, ['complete JSON object not found']
    try:
        value = json.loads(re.sub(',\\s*([}\\]])', '\\1', block))
    except (json.JSONDecodeError, TypeError) as error:
        return None, [f"invalid JSON: {error}"]
    if not isinstance(value, dict):
        return None, ['JSON payload must be an object']
    return value, []


def _validate_summary(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if set(payload) != {'summary'}:
        errors.append('summary payload must contain only the summary key')
    if not isinstance(payload.get('summary'), str) or not payload['summary'].strip():
        errors.append('summary must be a non-empty string')
    return errors


def _validate_label_pair(
    payload: dict[str, Any], allowed: tuple[str, ...], field: str
) -> list[str]:
    errors: list[str] = []
    if set(payload) != {'primary', 'secondary'}:
        errors.append(f"{field} payload must contain only primary and secondary")
    primary = payload.get('primary')
    secondary = payload.get('secondary')
    if primary not in allowed:
        errors.append(
            f"invalid {field}.primary: {primary!r}; choose one of: {', '.join(allowed)}"
        )
    if secondary is not None and secondary not in allowed:
        errors.append(
            f"invalid {field}.secondary: {secondary!r}; "
            f"choose one of: {', '.join(allowed)}, or JSON null"
        )
    if primary and secondary and primary == secondary:
        errors.append(f"{field}.primary and {field}.secondary must differ")
    return errors


def _run_component(
    generator: Any,
    *,
    name: str,
    prompt: str,
    validator: Callable[[dict[str, Any]], list[str]],
    seed: int,
    max_retries: int,
    max_new_tokens: int,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    attempts: list[dict[str, Any]] = []
    latest_errors: list[str] = []
    for attempt in range(max_retries):
        current_prompt = prompt
        if latest_errors:
            current_prompt += (
                '\n\n[이전 출력 검증 오류]\n- '
                + '\n- '.join(latest_errors)
                + '\n위 오류만 수정해 완전한 JSON 하나를 다시 출력하세요.'
            )
        raw: str | None = None
        try:
            raw = generator.generate(
                current_prompt,
                max_new_tokens=max_new_tokens,
                temperature=0.0,
                top_p=1.0,
                seed=seed + attempt,
            )
            payload, parse_errors = _json_object(raw)
            latest_errors = parse_errors or validator(payload or {})
            valid = payload is not None and not latest_errors
            attempts.append(
                {
                    "attempt": attempt + 1,
                    'valid': valid,
                    'errors': latest_errors,
                    "raw_response": None if valid else raw,
                }
            )
            if valid:
                return payload, {
                    "task": name,
                    'valid': True,
                    'attempts': attempt + 1,
                    "history": attempts,
                }
        except Exception as error:
            latest_errors = [str(error)]
            attempts.append(
                {
                    "attempt": attempt + 1,
                    'valid': False,
                    'errors': latest_errors,
                    "raw_response": raw,
                }
            )
    return None, {
        "task": name,
        'valid': False,
        'attempts': max_retries,
        'errors': latest_errors,
        "history": attempts,
    }


def build_task_prompt(
    task: str,
    worry: str,
    understanding: dict[str, Any] | None = None,
) -> str:
    if task == 'understanding':
        return understanding_user_content(worry)
    if task == 'intervention':
        if understanding is None:
            raise ValueError('v2 intervention requires understanding output')
        errors = validate_understanding(understanding)
        if errors:
            raise ValueError(f"Invalid understanding input: {'; '.join(errors)}")
        return intervention_user_content(worry, understanding)
    raise ValueError(f"Unknown v2 task: {task}")


def run_v2_task(
    generator: Any,
    *,
    task: str,
    worry: str,
    understanding: dict[str, Any] | None,
    seed: int,
    max_retries: int,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    'Run one schema-v2 task with deterministic validation retries.'
    base_prompt = build_task_prompt(task, worry, understanding)
    attempts: list[dict[str, Any]] = []
    latest_errors: list[str] = []
    for attempt in range(max_retries):
        prompt = base_prompt
        if latest_errors:
            prompt += (
                '\n\n[이전 출력 검증 오류]\n- '
                + '\n- '.join(latest_errors)
                + '\n위 오류만 수정해 완전한 JSON 하나를 다시 출력하세요.'
            )
        try:
            raw = generator.generate(
                prompt,
                max_new_tokens=640,
                temperature=0.0,
                top_p=1.0,
                seed=seed + attempt,
            )
            parsed = parse_json_response(raw, task)
            attempts.append(
                {
                    "attempt": attempt + 1,
                    'valid': parsed['valid'],
                    'errors': parsed['errors'],
                    "raw_response": raw if not parsed['valid'] else None,
                }
            )
            if parsed['valid']:
                return parsed['payload'], {
                    'valid': True,
                    'attempts': attempt + 1,
                    "history": attempts,
                }
            latest_errors = list(parsed['errors'])
        except Exception as error:
            latest_errors = [str(error)]
            attempts.append(
                {
                    "attempt": attempt + 1,
                    'valid': False,
                    'errors': latest_errors,
                    "raw_response": None,
                }
            )
    return None, {
        'valid': False,
        'attempts': max_retries,
        'errors': latest_errors,
        "history": attempts,
    }


def extract_worry_labels(
    generator: Any,
    worry: str,
    *,
    seed: int,
    max_retries: int = 3,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    'Run independent summary, Emotion, and Situation extraction stages.'
    specifications = (
        (
            'summary',
            summary_user_content(worry),
            _validate_summary,
            seed,
            256,
        ),
        (
            'emotion',
            emotion_user_content(worry),
            lambda value: _validate_label_pair(value, EMOTION_LABELS, 'emotion'),
            seed + 1_000,
            128,
        ),
        (
            'situation',
            situation_user_content(worry),
            lambda value: _validate_label_pair(value, SITUATION_LABELS, 'situation'),
            seed + 2_000,
            128,
        ),
    )
    payloads: dict[str, dict[str, Any]] = {}
    stages: dict[str, dict[str, Any]] = {}
    for name, prompt, validator, stage_seed, max_new_tokens in specifications:
        payload, validation = _run_component(
            generator,
            name=name,
            prompt=prompt,
            validator=validator,
            seed=stage_seed,
            max_retries=max_retries,
            max_new_tokens=max_new_tokens,
        )
        stages[name] = validation
        if payload is None:
            return None, {
                'valid': False,
                'attempts': sum(stage['attempts'] for stage in stages.values()),
                "failed_stage": name,
                'errors': validation.get('errors', []),
                "stages": stages,
            }
        payloads[name] = payload

    understanding = {
        'summary': payloads['summary']['summary'].strip(),
        'emotion': payloads['emotion'],
        'situation': payloads['situation'],
    }
    errors = validate_understanding(understanding)
    return understanding if not errors else None, {
        'valid': not errors,
        'attempts': sum(stage['attempts'] for stage in stages.values()),
        'errors': errors,
        "stages": stages,
    }
