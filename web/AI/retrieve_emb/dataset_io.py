"""Strict, explicit dataset inputs shared by offline retrieval commands."""
import csv
import json
from pathlib import Path

from retrieve.records import context, identifier


def read_records(path: Path) -> list[dict]:
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as source:
        if path.suffix.lower() == ".csv":
            rows = list(csv.DictReader(source))
        elif path.suffix.lower() == ".json":
            rows = json.load(source)
        else:
            rows = [json.loads(line) for line in source if line.strip()]
    if not isinstance(rows, list) or not rows or any(not isinstance(r, dict) for r in rows):
        raise ValueError(f"Expected a nonempty list of records: {path}")
    return rows


def validate_corpus(rows: list[dict], kind: str) -> list[dict]:
    id_key, text_key = ("sample_id", "worry") if kind == "worry" else ("quote_id", "quote")
    seen = set()
    if not rows:
        raise ValueError(f"Empty {kind} corpus")
    result = []
    for position, row in enumerate(rows, 1):
        record_id = identifier(row.get(id_key))
        if record_id in seen:
            raise ValueError(f"Duplicate {id_key}: {record_id}")
        seen.add(record_id)
        if not isinstance(row.get(text_key), str) or not row[text_key].strip():
            raise ValueError(f"{kind} row {position}: missing {text_key}")
        if not context(row):
            raise ValueError(f"{kind} {record_id}: missing summary/case; run label extraction first")
        result.append({**row, id_key: record_id})
    return result
