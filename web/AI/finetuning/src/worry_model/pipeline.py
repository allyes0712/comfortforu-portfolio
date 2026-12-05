from __future__ import annotations

from typing import Any

from .prompting import user_content as v1_user_content
from .prompts_v2 import intervention_user_content, understanding_user_content
from .schema import LABELS, parse_model_response as parse_v1_response, valid_predictions
from .schema_v2 import parse_json_response, validate_understanding


def build_prompt(
    schema_version: str,
    task: str,
    worry: str,
    understanding: dict[str, Any] | None = None,
) -> str:
    version = schema_version.lower()
    if version == "v1":
        if task not in {"analysis", "understanding"}:
            raise ValueError("v1 supports only the combined analysis task")
        return v1_user_content(worry)
    if version != "v2":
        raise ValueError(f"Unknown schema version: {schema_version}")
    if task == "understanding":
        return understanding_user_content(worry)
    if task == "intervention":
        if understanding is None:
            raise ValueError("v2 intervention requires understanding output")
        errors = validate_understanding(understanding)
        if errors:
            raise ValueError(f"Invalid understanding input: {'; '.join(errors)}")
        return intervention_user_content(worry, understanding)
    raise ValueError(f"Unknown v2 task: {task}")


def parse_and_validate(schema_version: str, task: str, response: str) -> dict[str, Any]:
    version = schema_version.lower()
    if version == "v2":
        return parse_json_response(response, task)
    if version != "v1":
        raise ValueError(f"Unknown schema version: {schema_version}")
    if task not in {"analysis", "understanding"}:
        raise ValueError("v1 supports only the combined analysis task")
    parsed = parse_v1_response(response)
    prediction = valid_predictions(parsed)
    errors = []
    if not parsed["case"]:
        errors.append("empty case")
    for key in ("emotion", "situation"):
        if not 1 <= len(prediction[key]) <= 2:
            errors.append(f"{key} must contain 1-2 valid labels")
    for key in ("solution", "behavior"):
        if prediction[key] not in LABELS[key]:
            errors.append(f"invalid {key}")
    return {
        "schema_version": "v1",
        "task": "analysis",
        "payload": {
            "case": parsed["case"],
            "emotion": prediction["emotion"],
            "situation": prediction["situation"],
            "solution": prediction["solution"],
            "behavior": prediction["behavior"],
        },
        "json_found": parsed["json_found"],
        "json_parse_success": parsed["json_parse_success"],
        "valid": not errors,
        "errors": errors,
        "raw_response": response,
    }
