from __future__ import annotations

from pathlib import Path
from typing import Any

from .prompting import training_example
from .schema import normalize_record, validate_record


def read_records(path: str | Path, max_worry_chars: int | None = None) -> list[dict[str, Any]]:
    import pandas as pd

    frame = pd.read_csv(path)
    required = {"worry", "case", "emotion", "situation", "solution", "behavior"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing columns in {path}: {', '.join(sorted(missing))}")

    records: list[dict[str, Any]] = []
    failures: list[str] = []
    for index, raw in enumerate(frame.to_dict("records")):
        record = normalize_record(raw)
        if max_worry_chars and len(record["worry"]) > max_worry_chars:
            continue
        errors = validate_record(record)
        if errors:
            failures.append(f"row {index}: {'; '.join(errors)}")
            continue
        records.append(record)

    if failures:
        preview = "\n".join(failures[:10])
        raise ValueError(f"Invalid dataset rows ({len(failures)} total):\n{preview}")
    if not records:
        raise ValueError(f"No usable rows in {path}")
    return records


def training_dataset(
    path: str | Path,
    tokenizer: Any,
    max_length: int,
    max_worry_chars: int | None,
    template_kwargs: dict[str, Any] | None = None,
):
    from datasets import Dataset

    rows = [
        training_example(tokenizer, record, max_length, template_kwargs=template_kwargs)
        for record in read_records(path, max_worry_chars=max_worry_chars)
    ]
    rows = [row for row in rows if any(label != -100 for label in row["labels"])]
    if not rows:
        raise ValueError("All assistant responses were truncated; increase data.max_length")
    return Dataset.from_list(rows)
