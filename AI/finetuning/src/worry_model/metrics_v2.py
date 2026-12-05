from __future__ import annotations

from collections import Counter
from typing import Any

from .schema_v2 import validate_intervention, validate_understanding


def _mean(values: list[bool]) -> float:
    return sum(values) / len(values) if values else 0.0


def summarize_understanding(
    gold: list[dict[str, Any]],
    predicted: list[dict[str, Any]],
) -> dict[str, float | int]:
    if len(gold) != len(predicted):
        raise ValueError("gold and predicted row counts differ")
    invalid_gold = [index for index, value in enumerate(gold) if validate_understanding(value)]
    if invalid_gold:
        raise ValueError(f"invalid gold understanding rows: {invalid_gold[:10]}")
    pred_valid = [not validate_understanding(value) for value in predicted]
    metrics: dict[str, float | int] = {
        "n_samples": len(gold),
        "prediction_valid_rate": _mean(pred_valid),
    }
    for field in ("emotion", "situation"):
        primary = [
            valid and gold_row[field]["primary"] == pred_row[field]["primary"]
            for gold_row, pred_row, valid in zip(gold, predicted, pred_valid)
        ]
        secondary = [
            valid and gold_row[field]["secondary"] == pred_row[field]["secondary"]
            for gold_row, pred_row, valid in zip(gold, predicted, pred_valid)
        ]
        pair = [left and right for left, right in zip(primary, secondary)]
        metrics[f"{field}_primary_accuracy"] = _mean(primary)
        metrics[f"{field}_secondary_accuracy"] = _mean(secondary)
        metrics[f"{field}_pair_exact_rate"] = _mean(pair)
    return metrics


def _action_signature(payload: dict[str, Any]) -> Counter[tuple[str, str]]:
    return Counter((action["direction"], action["target"]) for action in payload["actions"])


def summarize_intervention(
    gold: list[dict[str, Any]],
    predicted: list[dict[str, Any]],
) -> dict[str, float | int]:
    if len(gold) != len(predicted):
        raise ValueError("gold and predicted row counts differ")
    invalid_gold = [index for index, value in enumerate(gold) if validate_intervention(value)]
    if invalid_gold:
        raise ValueError(f"invalid gold intervention rows: {invalid_gold[:10]}")
    pred_valid = [not validate_intervention(value) for value in predicted]
    support_exact = []
    action_count_exact = []
    direction_target_exact = []
    for gold_row, pred_row, valid in zip(gold, predicted, pred_valid):
        support_exact.append(valid and gold_row["support_strategy"] == pred_row["support_strategy"])
        action_count_exact.append(valid and len(gold_row["actions"]) == len(pred_row["actions"]))
        direction_target_exact.append(valid and _action_signature(gold_row) == _action_signature(pred_row))
    return {
        "n_samples": len(gold),
        "prediction_valid_rate": _mean(pred_valid),
        "support_strategy_accuracy": _mean(support_exact),
        "action_count_accuracy": _mean(action_count_exact),
        "action_direction_target_exact_rate": _mean(direction_target_exact),
    }
