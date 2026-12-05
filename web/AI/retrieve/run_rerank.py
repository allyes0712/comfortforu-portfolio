"""CLI for explicit input files and a locally installed embedding model."""
import argparse
import csv
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieve import HybridRetriever, RerankConfig


def read_records(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        if path.suffix.lower() == ".csv":
            rows = list(csv.DictReader(source))
        elif path.suffix.lower() == ".jsonl":
            rows = [json.loads(line) for line in source if line.strip()]
        else:
            rows = json.load(source)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{path}: expected a list of record objects")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("worries", "quotes", "queries", "output", "model-dir"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--config", type=Path, help="JSON object with RerankConfig overrides")
    args = parser.parse_args()
    if args.output.resolve() in {p.resolve() for p in (args.worries, args.quotes, args.queries, args.config) if p}:
        raise ValueError("Output must not overwrite an input file")
    if not args.model_dir.is_dir():
        raise ValueError("--model-dir must point to an existing local embedding model")
    config = RerankConfig(**json.loads(args.config.read_text(encoding="utf-8"))) if args.config else RerankConfig()
    worries, quotes, queries = [read_records(p) for p in (args.worries, args.quotes, args.queries)]
    from sentence_transformers import SentenceTransformer

    engine = HybridRetriever(worries, quotes, SentenceTransformer(str(args.model_dir.resolve())), config)
    results = [engine.search(query) for query in queries]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as target:
        for result in results:
            target.write(json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
    print(f"Wrote {len(results)} query results to {args.output}")


if __name__ == "__main__":
    main()
