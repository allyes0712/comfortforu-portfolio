from __future__ import annotations

from typing import Any

from .schema import normalize_record, parse_list
from .schema_v2 import ACTION_TARGETS, EMOTION_LABELS, SITUATION_LABELS, SUPPORT_STRATEGIES


SITUATION_V1_TO_V2 = {
    "실패/좌절": "실패/미달",
}

SUPPORT_STRATEGY_V1_TO_V2 = {
    "Motivation": "HOPE_MOTIVATION",
    "Hope Induction": "HOPE_MOTIVATION",
    "Normative Guidance": "GROUNDING_GUIDANCE",
    "Reality Check": "GROUNDING_GUIDANCE",
    "Isolation Relief": "SOCIAL_CONNECTION",
    "Perspective Shift": "PERSPECTIVE_SHIFT",
    "Psychological Relief": "PSYCHOLOGICAL_RELIEF",
    "Self-Acceptance": "SELF_ACCEPTANCE",
    "Emotional Validation": "EMOTIONAL_VALIDATION",
}

ACTION_TARGET_V1_TO_V2 = {
    "Activity": "ACTIVITY",
    "Planning": "PLANNING",
    "Communication": "COMMUNICATION",
    "Recording": "RECORDING",
    "Small_Accomplishment": "SMALL_ACCOMPLISHMENT",
}


def normalize_situation(value: str) -> str:
    return SITUATION_V1_TO_V2.get(value, value)


def normalize_support_strategy(value: str) -> str | None:
    mapped = SUPPORT_STRATEGY_V1_TO_V2.get(value)
    return mapped if mapped in SUPPORT_STRATEGIES else None


def normalize_action_target(value: Any) -> tuple[str | None, str | None]:
    target = "" if value is None else str(value).strip()
    if target == "SNS":
        return None, "SNS target requires contextual relabeling"
    mapped = ACTION_TARGET_V1_TO_V2.get(target, target)
    if mapped in ACTION_TARGETS:
        return mapped, None
    return None, f"unknown action target: {target!r}"


def _ordered_pair(
    values: Any,
    allowed: tuple[str, ...],
    field: str,
    normalizer=lambda value: value,
) -> tuple[dict[str, str | None], list[str], list[str]]:
    parsed = [normalizer(value) for value in parse_list(values)]
    warnings: list[str] = []
    unresolved: list[str] = []
    invalid = [value for value in parsed if value not in allowed]
    if invalid:
        unresolved.append(f"invalid {field} labels: {invalid}")
    if not parsed:
        unresolved.append(f"missing {field}.primary")
        return {"primary": None, "secondary": None}, warnings, unresolved
    if len(parsed) > 2:
        unresolved.append(f"{field} contains more than two labels")
    if len(parsed) >= 2:
        warnings.append(
            f"{field} label order was preserved as primary/secondary but does not prove semantic priority"
        )
        unresolved.append(f"{field} primary/secondary needs semantic review")
    primary = parsed[0]
    secondary = parsed[1] if len(parsed) >= 2 else None
    if primary == secondary:
        unresolved.append(f"{field} primary and secondary are identical")
    return {"primary": primary, "secondary": secondary}, warnings, unresolved


def migrate_understanding(record: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    normalized = normalize_record(record)
    emotion, emotion_warnings, emotion_unresolved = _ordered_pair(
        normalized["emotion"], EMOTION_LABELS, "emotion"
    )
    situation, situation_warnings, situation_unresolved = _ordered_pair(
        normalized["situation"], SITUATION_LABELS, "situation", normalize_situation
    )
    understanding = {
        "summary": normalized["case"],
        "emotion": emotion,
        "situation": situation,
    }
    warnings = emotion_warnings + situation_warnings
    unresolved = emotion_unresolved + situation_unresolved
    if not understanding["summary"]:
        unresolved.append("missing summary")
    return understanding, warnings, unresolved


def migrate_actions(actions: Any) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    if not isinstance(actions, list):
        return [], ["missing legacy actions"], []
    migrated: list[dict[str, Any]] = []
    unresolved: list[str] = []
    legacy: list[dict[str, Any]] = []
    for index, action in enumerate(actions):
        if not isinstance(action, dict):
            unresolved.append(f"actions[{index}] is not an object")
            continue
        legacy_mode = action.get("mode", action.get("action"))
        legacy_target = action.get("target")
        target, target_issue = normalize_action_target(legacy_target)
        migrated.append({
            "direction": None,
            "target": target,
            "reason": str(action.get("reason") or "").strip(),
        })
        legacy.append({"mode": legacy_mode, "target": legacy_target})
        unresolved.append(
            f"actions[{index}].direction requires relabeling; legacy mode and global behavior were not copied"
        )
        if target_issue:
            unresolved.append(f"actions[{index}].target: {target_issue}")
        if not migrated[-1]["reason"]:
            unresolved.append(f"actions[{index}].reason is empty")
    if not 1 <= len(migrated) <= 2:
        unresolved.append(f"actions count requires review: {len(migrated)}")
    return migrated, unresolved, legacy


def migrate_record(
    analysis_record: dict[str, Any],
    action_record: dict[str, Any] | None = None,
    source_index: int | None = None,
) -> dict[str, Any]:
    normalized = normalize_record(analysis_record)
    understanding, warnings, unresolved = migrate_understanding(analysis_record)
    strategy = normalize_support_strategy(normalized["solution"])
    if strategy is None:
        unresolved.append(f"support_strategy cannot be mapped: {normalized['solution']!r}")

    action_payload = (action_record or {}).get("output", {}).get("actions")
    actions, action_unresolved, legacy_actions = migrate_actions(action_payload)
    unresolved.extend(action_unresolved)

    action_input = (action_record or {}).get("input", {})
    action_worry = str(action_input.get("worry") or "").strip()
    if action_worry and action_worry != normalized["worry"]:
        warnings.append("action dataset contains a different worry text at the aligned index")

    behavior = normalized["behavior"]
    if behavior:
        warnings.append("legacy global behavior_direction was preserved only as metadata")

    return {
        "schema_version": "v2-migration-candidate",
        "source_index": source_index,
        "worry": normalized["worry"],
        "understanding": understanding,
        "intervention": {
            "support_strategy": strategy,
            "actions": actions,
        },
        "migration": {
            "needs_relabel": bool(unresolved),
            "unresolved": unresolved,
            "warnings": warnings,
            "legacy": {
                "behavior_direction": behavior,
                "actions": legacy_actions,
                "action_worry": action_worry or None,
            },
        },
    }
