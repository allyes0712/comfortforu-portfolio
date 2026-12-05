"""Legacy-compatible Quote inference flows."""
from __future__ import annotations

from typing import Any, Callable

from .quote_prompts import (
    LEGACY_QUOTE_SOLUTIONS,
    QUOTE_BEHAVIORS,
    SITUATION_LABELS,
    quote_behavior_content,
    quote_case_content,
    quote_embedding_case_content,
    quote_situation_content,
    quote_solution_content,
)
from .worry_extractor import _run_component


def _text_payload_validator(key: str) -> Callable[[dict[str, Any]], list[str]]:
    def validate(payload: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        if set(payload) != {key}:
            errors.append(f"payload must contain only the {key} key")
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            errors.append(f"{key} must be a non-empty string")
        return errors

    return validate


def _validate_situation(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if set(payload) != {"situation", "reason"}:
        errors.append("situation payload must contain only situation and reason")
    labels = payload.get("situation")
    if not isinstance(labels, list) or len(labels) != 2:
        errors.append("situation must contain exactly 2 labels")
    elif len(set(labels)) != 2:
        errors.append("situation labels must differ")
    elif any(label not in SITUATION_LABELS for label in labels):
        errors.append(f"invalid situation labels: {labels!r}")
    if not isinstance(payload.get("reason"), str) or not payload["reason"].strip():
        errors.append("situation reason must be a non-empty string")
    return errors


def _validate_choice_payload(
    payload: dict[str, Any], key: str, allowed: tuple[str, ...]
) -> list[str]:
    errors: list[str] = []
    if set(payload) != {key, "reason"}:
        errors.append(f"{key} payload must contain only {key} and reason")
    if payload.get(key) not in allowed:
        errors.append(f"invalid {key}: {payload.get(key)!r}")
    if not isinstance(payload.get("reason"), str) or not payload["reason"].strip():
        errors.append(f"{key} reason must be a non-empty string")
    return errors


def _run(
    generator: Any,
    *,
    name: str,
    prompt: str,
    validator: Callable[[dict[str, Any]], list[str]],
    seed: int,
    max_retries: int,
    max_new_tokens: int = 256,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    return _run_component(
        generator,
        name=name,
        prompt=prompt,
        validator=validator,
        seed=seed,
        max_retries=max_retries,
        max_new_tokens=max_new_tokens,
    )


def extract_quote_case_situation(
    generator: Any,
    quote: str,
    *,
    seed: int,
    max_retries: int = 3,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Reproduce the final legacy Quote labeling flow: case + 2 Situations."""
    stages: dict[str, Any] = {}
    case, stages["case"] = _run(
        generator,
        name="quote_case",
        prompt=quote_case_content(quote),
        validator=_text_payload_validator("case"),
        seed=seed,
        max_retries=max_retries,
    )
    if case is None:
        return None, _failed_validation(stages, "case")

    situation, stages["situation"] = _run(
        generator,
        name="quote_situation",
        prompt=quote_situation_content(quote),
        validator=_validate_situation,
        seed=seed + 1_000,
        max_retries=max_retries,
    )
    if situation is None:
        return None, _failed_validation(stages, "situation")

    return {
        "case": case["case"].strip(),
        "situation": situation["situation"],
    }, _successful_validation(stages)


def extract_quote_embedding_profile(
    generator: Any,
    quote: str,
    *,
    seed: int,
    max_retries: int = 3,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Reproduce the legacy embedding flow: behavior -> solution -> user case."""
    stages: dict[str, Any] = {}
    behavior, stages["behavior"] = _run(
        generator,
        name="quote_behavior",
        prompt=quote_behavior_content(quote),
        validator=lambda value: _validate_choice_payload(
            value, "behavior", QUOTE_BEHAVIORS
        ),
        seed=seed,
        max_retries=max_retries,
    )
    if behavior is None:
        return None, _failed_validation(stages, "behavior")

    solution, stages["solution"] = _run(
        generator,
        name="quote_solution",
        prompt=quote_solution_content(quote, behavior["behavior"]),
        validator=lambda value: _validate_choice_payload(
            value, "solution", LEGACY_QUOTE_SOLUTIONS
        ),
        seed=seed + 1_000,
        max_retries=max_retries,
    )
    if solution is None:
        return None, _failed_validation(stages, "solution")

    case, stages["case"] = _run(
        generator,
        name="quote_embedding_case",
        prompt=quote_embedding_case_content(
            quote, behavior["behavior"], solution["solution"]
        ),
        validator=_text_payload_validator("case"),
        seed=seed + 2_000,
        max_retries=max_retries,
        max_new_tokens=384,
    )
    if case is None:
        return None, _failed_validation(stages, "case")

    return {
        "behavior": behavior["behavior"],
        "solution": solution["solution"],
        "case": case["case"].strip(),
    }, _successful_validation(stages)


def _successful_validation(stages: dict[str, Any]) -> dict[str, Any]:
    return {
        "valid": True,
        "attempts": sum(stage["attempts"] for stage in stages.values()),
        "errors": [],
        "stages": stages,
    }


def _failed_validation(stages: dict[str, Any], failed_stage: str) -> dict[str, Any]:
    failed = stages[failed_stage]
    return {
        "valid": False,
        "attempts": sum(stage["attempts"] for stage in stages.values()),
        "failed_stage": failed_stage,
        "errors": failed.get("errors", []),
        "stages": stages,
    }
