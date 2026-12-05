"""Checkpointed Quote extraction using both v3 flows."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from difflib import SequenceMatcher
from datetime import datetime, timezone

PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PIPELINE))

from common.ollama_inference import OllamaTextGenerator
from label_extraction import (
    QUOTE_PROMPT_VERSION, extract_quote_case_situation, extract_quote_embedding_profile,
)


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def legacy_snapshot():
    repo = PIPELINE.parents[1]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo).decode().strip()
    source_path = "AI/data/inputs/quote.csv"
    ids_path = "AI/data/outputs/meta/quote.csv"

    def read(path):
        data = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=repo)
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))

    originals, old_labels = read(source_path), read(ids_path)
    if len(originals) != len(old_labels):
        raise ValueError("Legacy source and ID table have different lengths")
    rows = []
    for original, old in zip(originals, old_labels):
        source = {k.strip(): v for k, v in original.items()}
        original_text = source.pop("contents").strip()
        quote_text = old["quote"].strip()
        if SequenceMatcher(None, original_text, quote_text).ratio() < 0.9:
            raise ValueError("Legacy source and quote_id order differ")
        rows.append({"quote_id": old["quote_id"], "quote": quote_text,
                     "source_metadata": source, "original_quote": original_text,
                     "source_text_differs": original_text != quote_text})
    return rows, {"git_revision": revision, "source": source_path, "id_source": ids_path}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--legacy-git", action="store_true", help="Read original 262 Quotes and IDs from HEAD")
    inputs.add_argument("--input", type=Path, help="JSON array of quote_id/quote records")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if args.input and (args.input.resolve() == output or output in args.input.resolve().parents):
        raise ValueError("Input must be outside output directory")
    if args.resume:
        manifest = json.loads((output / "run_config.json").read_text(encoding="utf-8"))
        rows = json.loads((output / "input.json").read_text(encoding="utf-8"))
        provenance = manifest["provenance"]
    elif args.legacy_git:
        rows, provenance = legacy_snapshot()
    else:
        rows = json.loads(args.input.read_text(encoding="utf-8-sig"))
        provenance = {"input": str(args.input.resolve())}
    if not isinstance(rows, list) or not rows:
        raise ValueError("Input must be a nonempty list")
    ids = []
    for row in rows:
        if not isinstance(row.get("quote"), str) or not row["quote"].strip():
            raise ValueError("Empty Quote text")
        if row.get("quote_id") is None or not str(row["quote_id"]).strip():
            raise ValueError("Missing quote_id")
        ids.append(str(row["quote_id"]))
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate quote_id")
    config = json.loads((PIPELINE / "configs/gemma4.json").read_text(encoding="utf-8"))["models"]["analysis"]
    config = {**config, "num_ctx": 8192}
    contract = {
        "prompt_version": QUOTE_PROMPT_VERSION, "model": config, "seed": 3407,
        "input_sha256": hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        "code_sha256": hashlib.sha256(b"".join((PIPELINE / "label_extraction" / name).read_bytes()
            for name in ("quote_prompts.py", "quote_extractor.py", "worry_prompts.py", "worry_extractor.py"))).hexdigest(),
    }
    if args.resume:
        if manifest["contract"] != contract:
            raise ValueError("Resume model, prompts, code or input differs from saved run")
    else:
        output.mkdir(parents=True, exist_ok=False)
        (output / "checkpoints").mkdir()
        write_json(output / "input.json", rows)
        write_json(output / "run_config.json", {"contract": contract, "provenance": provenance,
                    "count": len(rows), "created_at": datetime.now(timezone.utc).isoformat()})
    print(f"OUTPUT={output}\nQUOTES={len(rows)}", flush=True)
    if args.prepare_only:
        return 0
    model = OllamaTextGenerator(config)
    successes, failures = [], []
    for index, source in enumerate(rows):
        path = output / "checkpoints" / f"{index:06d}.json"
        row = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {**source, "prompt_version": QUOTE_PROMPT_VERSION}
        if not row.get("label_validation", {}).get("valid"):
            row["labels"], row["label_validation"] = extract_quote_case_situation(
                model, source["quote"], seed=3407 + (index + 1) * 10000)
            write_json(path, row)
        if not row.get("profile_validation", {}).get("valid"):
            row["profile"], row["profile_validation"] = extract_quote_embedding_profile(
                model, source["quote"], seed=8407 + (index + 1) * 10000)
            write_json(path, row)
        valid = row["label_validation"]["valid"] and row["profile_validation"]["valid"]
        if valid:
            successes.append({**source, "case": row["profile"]["case"],
                "label_case": row["labels"]["case"], "situation": row["labels"]["situation"],
                "behavior": row["profile"]["behavior"], "solution": row["profile"]["solution"],
                "prompt_version": QUOTE_PROMPT_VERSION})
        else:
            failures.append(row)
        write_json(output / "progress.json", {"processed": index + 1, "total": len(rows),
            "successful": len(successes), "failed": len(failures), "last_quote_id": source["quote_id"]})
        print(f"[{index+1}/{len(rows)}] id={source['quote_id']} valid={valid}", flush=True)
    for name, records in (("labeled_quotes.jsonl", successes), ("failures.jsonl", failures)):
        temporary = output / (name + ".tmp")
        with temporary.open("w", encoding="utf-8") as target:
            for row in records:
                target.write(json.dumps(row, ensure_ascii=False) + "\n")
        temporary.replace(output / name)
    print(f"DONE success={len(successes)} failed={len(failures)}", flush=True)
    return 2 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
