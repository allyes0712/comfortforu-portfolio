#!/usr/bin/env python3
"""Convert panel JSONL output to a compact JSON array for downstream use."""
from __future__ import annotations

import argparse
import json
from collections import OrderedDict
from pathlib import Path
from typing import Any, Iterable


OUTPUT_FIELDS = (
    "sample_id",
    "persona_id",
    "worry",
    "summary",
    "emotion_primary",
    "emotion_secondary",
    "predicted_situation_primary",
    "predicted_situation_secondary",
)
REQUIRED_FIELDS = (
    "sample_id",
    "persona_id",
    "worry",
    "summary",
    "emotion_primary",
    "predicted_situation_primary",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Keep persona/sample identifiers, worry, extracted meta labels, and "
            "summary from a panel JSONL file."
        )
    )
    parser.add_argument("input", type=Path, help="Input .jsonl file")
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        help="Output .json file (default: input filename with a .json suffix)",
    )
    return parser.parse_args()


def read_jsonl(path: Path) -> Iterable[tuple[int, dict[str, Any]]]:
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {error}") from error
            if not isinstance(row, dict):
                raise ValueError(f"JSONL row must be an object: {path}:{line_number}")
            yield line_number, row


def unwrap_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return the final combined row from either flat or checkpoint output."""
    combined = row.get("combined")
    if isinstance(combined, dict):
        return combined
    return row


def compact_row(row: dict[str, Any], *, source: Path, line_number: int) -> dict[str, Any]:
    row = unwrap_row(row)
    missing = [
        field
        for field in REQUIRED_FIELDS
        if field not in row or row[field] is None or row[field] == ""
    ]
    if missing:
        raise ValueError(
            f"Missing required fields at {source}:{line_number}: {', '.join(missing)}"
        )
    return {field: row.get(field) for field in OUTPUT_FIELDS}


def compact_jsonl(path: Path) -> list[dict[str, Any]]:
    """Compact rows and keep the last occurrence of each sample checkpoint."""
    latest: OrderedDict[str, dict[str, Any]] = OrderedDict()
    for line_number, raw_row in read_jsonl(path):
        row = compact_row(raw_row, source=path, line_number=line_number)
        sample_id = str(row["sample_id"])
        if sample_id in latest:
            del latest[sample_id]
        latest[sample_id] = row
    return list(latest.values())


def write_json(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def default_output_path(input_path: Path) -> Path:
    return input_path.with_suffix(".json")


def main() -> None:
    args = parse_args()
    input_path = args.input.resolve()
    output_path = (args.output or default_output_path(input_path)).resolve()
    if input_path == output_path:
        raise ValueError("Output path must differ from input path")
    rows = compact_jsonl(input_path)
    write_json(output_path, rows)
    print(f"Wrote {len(rows)} rows to {output_path}")


if __name__ == "__main__":
    main()
