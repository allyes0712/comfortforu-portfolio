"""Adapters for legacy CSV cells and current extraction records."""
import ast
import json
import math


def decode(value):
    if isinstance(value, str):
        value = value.strip()
        if value[:1] in ('[', '{', '"', "'"):
            try:
                return json.loads(value)
            except ValueError:
                try:
                    return ast.literal_eval(value)
                except (ValueError, SyntaxError):
                    raise ValueError(f"Malformed structured value: {value!r}")
    return value


def text(value):
    value = decode(value)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValueError(f"Expected scalar text, got {value!r}")
    return str(value).strip()


def labels(value):
    value = decode(value)
    if isinstance(value, dict):
        value = [value.get("primary"), value.get("secondary")]
    if not isinstance(value, (list, tuple)):
        value = [value]
    return {item for v in value if (item := text(v)) and item not in {"null", "None", "nan"}}


def identifier(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("Missing or invalid quote_id")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    result = text(value)
    if not result:
        raise ValueError("Missing quote_id")
    return result


def safe_ids(row):
    if "safe_quote_ids" not in row:
        raise ValueError("Every DB Worry requires safe_quote_ids from prior matching/Judge")
    values = decode(row["safe_quote_ids"])
    if not isinstance(values, (list, tuple)):
        raise ValueError("safe_quote_ids must be a list (use [] for no approved Quotes)")
    return {identifier(v) for v in values}


def context(row):
    understanding = decode(row.get("understanding", {})) or {}
    return text(row.get("summary") or row.get("case") or understanding.get("summary"))


def metadata(row):
    understanding = decode(row.get("understanding", {})) or {}
    intervention = decode(row.get("intervention", {})) or {}
    situation = row.get("situation", understanding.get("situation"))
    emotion = row.get("emotion", understanding.get("emotion"))
    if situation is None:
        situation = [row.get("predicted_situation_primary"), row.get("predicted_situation_secondary")]
    if emotion is None:
        emotion = [row.get("emotion_primary"), row.get("emotion_secondary")]
    actions = decode(row.get("actions", intervention.get("actions", []))) or []
    behavior = labels(row.get("behavior"))
    behavior.update(text(action.get("direction")) for action in actions)
    behavior.discard("")
    solution = labels(row.get("solution") or row.get("support_strategy")
                      or intervention.get("support_strategy") or row.get("direction"))
    return {
        "situation": {"실패/미달" if s == "실패/좌절" else s for s in labels(situation)},
        "emotion": labels(emotion),
        "behavior": behavior,
        "solution": solution,
    }


SUPPORT_MAP = {
    "Motivation": "HOPE_MOTIVATION", "Hope Induction": "HOPE_MOTIVATION",
    "Normative Guidance": "GROUNDING_GUIDANCE", "Reality Check": "GROUNDING_GUIDANCE",
    "Isolation Relief": "SOCIAL_CONNECTION", "Perspective Shift": "PERSPECTIVE_SHIFT",
    "Psychological Relief": "PSYCHOLOGICAL_RELIEF", "Self-Acceptance": "SELF_ACCEPTANCE",
    "Emotional Validation": "EMOTIONAL_VALIDATION",
}


def matching_solutions(left, right):
    # Preserve the nine legacy distinctions unless comparing to a v2 strategy.
    if (left | right) & set(SUPPORT_MAP.values()):
        left = {SUPPORT_MAP.get(v, v) for v in left}
        right = {SUPPORT_MAP.get(v, v) for v in right}
    return left & right
