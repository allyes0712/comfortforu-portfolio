"""Export the final Worry-Quote index as an Android-friendly asset bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Iterable

import numpy as np

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.records import context, identifier, labels, safe_ids, text


DEFAULT_INPUT = AI_ROOT / "data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1"
DEFAULT_OUTPUT = AI_ROOT / "data/retrieved/android_index/embeddinggemma_android_q4_v1"
FORMAT_VERSION = "comfortforu.android.retrieval.v1"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(value, encoding="utf-8", newline="\n")
    temporary.replace(path)


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    atomic_text(
        path,
        "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows),
    )


def write_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalized_labels(*values: Any) -> list[str]:
    result: set[str] = set()
    for value in values:
        result.update(labels(value))
    return sorted(result)


def slim_worry(row: dict[str, Any], embedding_row: int) -> dict[str, Any]:
    sample_id = text(row.get("sample_id"))
    worry = text(row.get("worry"))
    if not sample_id or not worry:
        raise ValueError(f"Worry row {embedding_row} requires sample_id and worry")
    result: dict[str, Any] = {
        "id": sample_id,
        "embedding_row": embedding_row,
        "worry": worry,
        "safe_quote_ids": sorted(safe_ids(row)),
    }
    summary = text(row.get("summary"))
    if summary:
        result["summary"] = summary
    emotion = normalized_labels(
        row.get("emotion"), row.get("emotion_primary"), row.get("emotion_secondary"),
    )
    situation = normalized_labels(
        row.get("situation"),
        row.get("predicted_situation_primary"),
        row.get("predicted_situation_secondary"),
    )
    if emotion:
        result["emotion"] = emotion
    if situation:
        result["situation"] = situation
    return result


def slim_quote(row: dict[str, Any], embedding_row: int) -> dict[str, Any]:
    quote_id = identifier(row.get("quote_id"))
    quote = text(row.get("quote"))
    case = context(row)
    if not quote or not case:
        raise ValueError(f"Quote {quote_id} requires quote and case")
    result: dict[str, Any] = {
        "id": quote_id,
        "embedding_row": embedding_row,
        "quote": quote,
        "case": case,
        "situation": normalized_labels(row.get("situation")),
    }
    if row.get("emotion"):
        result["emotion"] = normalized_labels(row.get("emotion"))
    for key in ("behavior", "solution"):
        value = text(row.get(key))
        if value:
            result[key] = value
    source = row.get("source_metadata")
    if isinstance(source, dict):
        compact = {
            key: value for key in ("author", "source", "type", "direct_url")
            if (value := source.get(key)) is not None
        }
        if compact:
            result["source"] = compact
    return result


def validate_matrix(matrix: np.ndarray, count: int, dimension: int, name: str) -> None:
    if matrix.shape != (count, dimension):
        raise ValueError(
            f"{name} shape {matrix.shape} differs from expected {(count, dimension)}"
        )
    if matrix.dtype != np.float32:
        raise ValueError(f"{name} must be float32, got {matrix.dtype}")
    if not np.isfinite(matrix).all():
        raise ValueError(f"{name} contains non-finite values")
    norms = np.linalg.norm(matrix, axis=1)
    if not np.allclose(norms, 1.0, atol=1e-4):
        raise ValueError(f"{name} must contain L2-normalized vectors")


def write_f32(path: Path, matrix: np.ndarray, chunk_rows: int = 1024) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("wb") as target:
        for start in range(0, matrix.shape[0], chunk_rows):
            chunk = np.asarray(matrix[start:start + chunk_rows], dtype="<f4", order="C")
            target.write(chunk.tobytes(order="C"))
    temporary.replace(path)


def export_android_index(
    input_dir: Path = DEFAULT_INPUT,
    output_dir: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    input_dir, output_dir = Path(input_dir), Path(output_dir)
    if input_dir.resolve() == output_dir.resolve():
        raise ValueError("Android output must differ from the Python index directory")
    source_manifest = json.loads((input_dir / "manifest.json").read_text(encoding="utf-8-sig"))
    worries = read_jsonl(input_dir / "worries.jsonl")
    quotes = read_jsonl(input_dir / "quotes.jsonl")
    dimension = int(source_manifest["embedding_dimension"])
    worry_vectors = np.load(input_dir / "worry_embeddings.npy", mmap_mode="r")
    quote_vectors = np.load(input_dir / "quote_case_embeddings.npy", mmap_mode="r")
    validate_matrix(worry_vectors, len(worries), dimension, "worry_embeddings")
    validate_matrix(quote_vectors, len(quotes), dimension, "quote_case_embeddings")

    slim_worries = [slim_worry(row, index) for index, row in enumerate(worries)]
    slim_quotes = [slim_quote(row, index) for index, row in enumerate(quotes)]
    worry_ids = [row["id"] for row in slim_worries]
    quote_ids = [row["id"] for row in slim_quotes]
    if len(set(worry_ids)) != len(worry_ids):
        raise ValueError("Worry IDs must be unique")
    if len(set(quote_ids)) != len(quote_ids):
        raise ValueError("Quote IDs must be unique")
    known_quotes = set(quote_ids)
    unknown = set().union(*(set(row["safe_quote_ids"]) for row in slim_worries)) - known_quotes
    if unknown:
        raise ValueError(f"Worry links reference unknown Quotes: {sorted(unknown)}")

    output_dir.mkdir(parents=True, exist_ok=True)
    worry_path = output_dir / "worries.jsonl"
    quote_path = output_dir / "quotes.jsonl"
    worry_ids_path = output_dir / "worry_ids.json"
    quote_ids_path = output_dir / "quote_ids.json"
    worry_vectors_path = output_dir / "worry_embeddings.f32"
    quote_vectors_path = output_dir / "quote_case_embeddings.f32"
    write_jsonl(worry_path, slim_worries)
    write_jsonl(quote_path, slim_quotes)
    write_json(worry_ids_path, {"row_to_id": worry_ids})
    write_json(quote_ids_path, {"row_to_id": quote_ids})
    write_f32(worry_vectors_path, worry_vectors)
    write_f32(quote_vectors_path, quote_vectors)

    model_artifact = source_manifest.get("model_artifact")
    compatibility = (
        "model-aligned-runtime-unverified" if model_artifact
        else "unverified"
    )
    compatibility_note = (
        "The corpus was embedded from the exact Android GGUF artifact, but parity with the "
        "Android llama.cpp pooling/tokenization runtime still requires an on-device test."
        if model_artifact else
        "Regenerate or verify vectors with the exact Android GGUF and llama.cpp settings "
        "before production deployment."
    )
    manifest = {
        "format": FORMAT_VERSION,
        "source_index_version": source_manifest.get("version"),
        "embedding_model": source_manifest.get("model"),
        "embedding_runtime": "ollama",
        "target_runtime_compatibility": compatibility,
        "compatibility_note": compatibility_note,
        "dimension": dimension,
        "dtype": "float32",
        "byte_order": "little-endian",
        "l2_normalized": True,
        "query_prefix": source_manifest.get("query_prefix"),
        "document_prefix": source_manifest.get("document_prefix"),
        "worry_count": len(slim_worries),
        "quote_count": len(slim_quotes),
        "approved_link_count": sum(len(row["safe_quote_ids"]) for row in slim_worries),
        "files": {
            "worries": worry_path.name,
            "quotes": quote_path.name,
            "worry_ids": worry_ids_path.name,
            "quote_ids": quote_ids_path.name,
            "worry_embeddings": worry_vectors_path.name,
            "quote_case_embeddings": quote_vectors_path.name,
        },
    }
    if model_artifact:
        manifest["model_artifact"] = {
            key: model_artifact[key]
            for key in ("name", "sha256", "size") if key in model_artifact
        }
    manifest_path = output_dir / "manifest.json"
    write_json(manifest_path, manifest)
    manifest["sha256"] = {
        path.name: sha256(path)
        for path in (
            worry_path, quote_path, worry_ids_path, quote_ids_path,
            worry_vectors_path, quote_vectors_path,
        )
    }
    write_json(manifest_path, manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = export_android_index(args.input_dir, args.output_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
