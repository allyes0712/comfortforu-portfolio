"""Build the final nonempty-safe-link Worry/Quote index with EmbeddingGemma."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.embeddinggemma import DOCUMENT_PREFIX, MODEL, QUERY_PREFIX, embed_to_npy, text_digest
from retrieve_emb.dataset_io import read_records, validate_corpus
from retrieve.records import context
from retrieve_emb.cluster_worries import DEFAULT_QUOTES, DEFAULT_WORRIES, read_jsonl

DEFAULT_LINKS = AI_ROOT / "data/retrieved/quote_worry_candidates/worry_quote_top50_full/safe_quote_ids_by_worry.jsonl"
DEFAULT_OUTPUT = AI_ROOT / "data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1"
_ANDROID_MODEL_CANDIDATE = (
    AI_ROOT.parent.parent / "comfortforu_kotlin/app/src/main/assets/models/embeddinggemma-300m-Q4_0.gguf"
)
DEFAULT_MODEL_ARTIFACT = _ANDROID_MODEL_CANDIDATE if _ANDROID_MODEL_CANDIDATE.is_file() else None


def sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def write_embedding_index(path: Path, ids: list[str]) -> dict:
    if len(set(ids)) != len(ids):
        raise ValueError(f"Embedding IDs must be unique: {path.name}")
    value = {
        "count": len(ids),
        "row_to_id": ids,
        "id_to_row": {identifier: row for row, identifier in enumerate(ids)},
    }
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    temporary.replace(path)
    return {"path": path.name, "count": len(ids)}


def merge_safe_links(worries: list[dict], links: list[dict], quote_ids: set[str]) -> tuple[list[dict], list[dict]]:
    worry_ids = [str(row["sample_id"]) for row in worries]
    if len(set(worry_ids)) != len(worry_ids):
        raise ValueError("Worry sample_ids must be unique")
    link_by_id = {}
    for row in links:
        sample_id = str(row.get("sample_id", ""))
        values = row.get("safe_quote_ids")
        if not sample_id or sample_id in link_by_id or not isinstance(values, list):
            raise ValueError("Safe-link rows require unique sample_id and a list")
        normalized = [str(value) for value in values]
        if len(set(normalized)) != len(normalized):
            raise ValueError(f"Duplicate safe Quote ID for {sample_id}")
        unknown = set(normalized) - quote_ids
        if unknown:
            raise ValueError(f"Unknown safe Quote IDs for {sample_id}: {sorted(unknown)}")
        link_by_id[sample_id] = normalized
    if set(link_by_id) != set(worry_ids):
        missing = set(worry_ids) - set(link_by_id)
        extra = set(link_by_id) - set(worry_ids)
        raise ValueError(f"Safe-link IDs differ from Worries: missing={len(missing)} extra={len(extra)}")
    kept, dropped = [], []
    for worry in worries:
        sample_id = str(worry["sample_id"])
        safe_ids = link_by_id[sample_id]
        if safe_ids:
            kept.append({**worry, "safe_quote_ids": safe_ids})
        else:
            dropped.append({
                "sample_id": sample_id, "reason": "no_approved_quote",
                "worry": worry["worry"],
            })
    return kept, dropped


def build(
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    links_path: Path = DEFAULT_LINKS,
    output: Path = DEFAULT_OUTPUT,
    model: str = MODEL,
    batch_size: int = 64,
    model_artifact: Path | None = None,
) -> dict:
    worries = validate_corpus(read_records(worries_path), "worry")
    quotes = validate_corpus(read_records(quotes_path), "quote")
    links = read_records(links_path)
    quote_ids = [str(row["quote_id"]) for row in quotes]
    if len(set(quote_ids)) != len(quote_ids):
        raise ValueError("Quote IDs must be unique")
    if any(not context(row) for row in quotes):
        raise ValueError("Every Quote requires a case or summary")
    kept, dropped = merge_safe_links(worries, links, set(quote_ids))
    if not kept:
        raise ValueError("No Worries have approved Quotes; cannot build an empty index")
    if model_artifact is not None and not Path(model_artifact).is_file():
        raise ValueError(f"Model artifact does not exist: {model_artifact}")
    worry_texts = [str(row["worry"]).strip() for row in kept]
    quote_texts = [context(row) for row in quotes]
    # Reject changed inputs before overwriting records paired with existing vectors.
    for name, texts in (("worry_embeddings", worry_texts), ("quote_case_embeddings", quote_texts)):
        state_path = output / f"{name}.json"
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state.get("digest") != text_digest(texts, model, "document"):
                raise ValueError("Index inputs/model changed; choose a new --output-dir")
        elif (output / f"{name}.npy").exists():
            raise ValueError(f"Embedding matrix exists without state: {name}")
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        for key, path in (("worries", worries_path), ("quotes", quotes_path), ("safe_links", links_path)):
            if previous.get("sources", {}).get(key, {}).get("sha256") != sha256(path):
                raise ValueError("Index source data changed; choose a new --output-dir")
    output.mkdir(parents=True, exist_ok=True)
    write_jsonl(output / "worries.jsonl", kept)
    write_jsonl(output / "dropped_worries.jsonl", dropped)
    write_jsonl(output / "quotes.jsonl", quotes)

    worry_index = write_embedding_index(
        output / "worry_embedding_index.json",
        [str(row["sample_id"]) for row in kept],
    )
    quote_index = write_embedding_index(
        output / "quote_embedding_index.json", quote_ids,
    )

    worry_texts = [str(row["worry"]).strip() for row in kept]
    quote_texts = [context(row) for row in quotes]
    worry_state = embed_to_npy(
        worry_texts, output / "worry_embeddings.npy",
        model=model, role="document", batch_size=batch_size,
    )
    quote_state = embed_to_npy(
        quote_texts, output / "quote_case_embeddings.npy",
        model=model, role="document", batch_size=batch_size,
    )
    worry_vectors = np.load(output / "worry_embeddings.npy", mmap_mode="r")
    quote_vectors = np.load(output / "quote_case_embeddings.npy", mmap_mode="r")
    if not (np.isfinite(worry_vectors).all() and np.isfinite(quote_vectors).all()):
        raise ValueError("Final embeddings contain non-finite values")
    if worry_vectors.shape[1] != quote_vectors.shape[1]:
        raise ValueError("Worry and Quote embedding dimensions differ")
    manifest = {
        "version": output.name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "query_prefix": QUERY_PREFIX,
        "document_prefix": DOCUMENT_PREFIX,
        "source_worry_count": len(worries),
        "indexed_worry_count": len(kept),
        "dropped_worry_count": len(dropped),
        "quote_count": len(quotes),
        "approved_link_count": sum(len(row["safe_quote_ids"]) for row in kept),
        "embedding_dimension": int(worry_vectors.shape[1]),
        "worry_embeddings": worry_state,
        "quote_case_embeddings": quote_state,
        "embedding_indexes": {
            "worries": worry_index,
            "quotes": quote_index,
        },
        "sources": {
            "worries": {"path": str(worries_path.resolve()), "sha256": sha256(worries_path)},
            "quotes": {"path": str(quotes_path.resolve()), "sha256": sha256(quotes_path)},
            "safe_links": {"path": str(links_path.resolve()), "sha256": sha256(links_path)},
        },
    }
    if model_artifact is not None:
        model_artifact = Path(model_artifact)
        if not model_artifact.is_file():
            raise ValueError(f"Model artifact does not exist: {model_artifact}")
        manifest["model_artifact"] = {
            "name": model_artifact.name,
            "path": str(model_artifact.resolve()),
            "sha256": sha256(model_artifact),
            "size": model_artifact.stat().st_size,
        }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worries", type=Path, default=DEFAULT_WORRIES)
    parser.add_argument("--quotes", type=Path, default=DEFAULT_QUOTES)
    parser.add_argument("--links", type=Path, default=DEFAULT_LINKS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--model-artifact", type=Path, default=DEFAULT_MODEL_ARTIFACT)
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()
    result = build(
        args.worries, args.quotes, args.links, args.output_dir,
        args.model, args.batch_size, args.model_artifact,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
