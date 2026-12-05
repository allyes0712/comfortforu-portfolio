from __future__ import annotations

from typing import Any

from .schema import LABELS


def example_f1(gold: list[str], predicted: list[str]) -> float:
    gold_set, predicted_set = set(gold), set(predicted)
    if not gold_set and not predicted_set:
        return 1.0
    if not gold_set or not predicted_set:
        return 0.0
    return 2 * len(gold_set & predicted_set) / (len(gold_set) + len(predicted_set))


def summarize(frame, case_similarities: list[float] | None = None) -> dict[str, Any]:
    import numpy as np
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.preprocessing import MultiLabelBinarizer

    metrics: dict[str, Any] = {"n_samples": int(len(frame))}
    metrics["json_found_rate"] = float(frame["json_found"].mean())
    metrics["json_parse_success_rate"] = float(frame["json_parse_success"].mean())

    for key in ("emotion", "situation"):
        mlb = MultiLabelBinarizer(classes=LABELS[key])
        gold = mlb.fit_transform(frame[f"gold_{key}"])
        predicted = mlb.transform(frame[f"pred_{key}"])
        metrics[f"{key}_f1_micro"] = float(f1_score(gold, predicted, average="micro", zero_division=0))
        metrics[f"{key}_f1_macro"] = float(f1_score(gold, predicted, average="macro", zero_division=0))
        metrics[f"{key}_example_f1_mean"] = float(np.mean([
            example_f1(g, p) for g, p in zip(frame[f"gold_{key}"], frame[f"pred_{key}"])
        ]))

    for key in ("solution", "behavior"):
        metrics[f"{key}_accuracy"] = float(accuracy_score(frame[f"gold_{key}"], frame[f"pred_{key}"]))
        metrics[f"{key}_f1_macro"] = float(f1_score(
            frame[f"gold_{key}"], frame[f"pred_{key}"], labels=LABELS[key], average="macro", zero_division=0
        ))

    metrics["format_ok_rate"] = float(frame["format_ok"].mean())
    metrics["all_labels_exact_rate"] = float(frame["all_labels_exact"].mean())
    metrics["latency_mean_sec"] = float(frame["latency_sec"].mean())
    metrics["tokens_per_sec_mean"] = float(frame["tokens_per_sec"].mean())
    if case_similarities is not None:
        frame["case_cosine_similarity"] = case_similarities
        metrics["case_cosine_similarity_mean"] = float(np.mean(case_similarities))

    score_keys = [
        "format_ok_rate", "emotion_example_f1_mean", "situation_example_f1_mean",
        "behavior_accuracy", "solution_accuracy",
    ]
    if "case_cosine_similarity_mean" in metrics:
        score_keys.append("case_cosine_similarity_mean")
    metrics["overall_proxy_score"] = float(np.mean([metrics[key] for key in score_keys]))
    return metrics
