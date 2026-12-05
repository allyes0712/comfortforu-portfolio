"""Embed masked Worry originals with a resumable Ollama cache."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieve_emb.mask_worry_text import DEFAULT_OUTPUT

MODEL = "qwen3-embedding:8b"


def load_texts(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as source:
        values = [json.loads(line)["masked_worry"] for line in source if line.strip()]
    if not values or any(not value.strip() for value in values):
        raise ValueError("Masked Worry texts must be nonempty")
    return list(dict.fromkeys(values))


def text_digest(texts: list[str], model: str) -> str:
    value = json.dumps({"model": model, "texts": texts}, ensure_ascii=False)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def ollama_embed(texts: list[str], model: str, url: str) -> np.ndarray:
    body = json.dumps({"model": model, "input": texts, "truncate": True}).encode("utf-8")
    request = urllib.request.Request(
        url.rstrip("/") + "/api/embed", body,
        {"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            vectors = json.load(response).get("embeddings")
    except urllib.error.HTTPError as error:
        if error.code == 400 and len(texts) > 1:
            middle = len(texts) // 2
            return np.vstack((
                ollama_embed(texts[:middle], model, url),
                ollama_embed(texts[middle:], model, url),
            ))
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Ollama embedding failed ({error.code}): {detail}") from error
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] != len(texts) or not np.isfinite(matrix).all():
        raise ValueError("Ollama returned invalid embeddings")
    lengths = np.linalg.norm(matrix, axis=1)
    if not np.all(lengths > 0):
        raise ValueError("Ollama returned zero embeddings")
    return matrix / lengths[:, None]


def embed(
    directory: Path = DEFAULT_OUTPUT,
    model: str = MODEL,
    url: str = "http://127.0.0.1:11434",
    batch_size: int = 16,
) -> dict:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    texts = load_texts(directory / "masked_worries.jsonl")
    digest = text_digest(texts, model)
    manifest_path = directory / "raw_embeddings.json"
    matrix_path = directory / "raw_embeddings.npy"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["digest"] != digest or manifest["model"] != model or manifest["count"] != len(texts):
            raise ValueError("Embedding cache belongs to different texts or model")
        if not matrix_path.exists():
            raise ValueError("Embedding manifest exists without matrix")
        matrix = np.load(matrix_path, mmap_mode="r+")
        if matrix.shape != (len(texts), manifest["dimension"]):
            raise ValueError("Embedding matrix shape differs from manifest")
        start = manifest["completed"]
    else:
        if matrix_path.exists():
            raise ValueError("Embedding matrix exists without manifest")
        first = ollama_embed(texts[:batch_size], model, url)
        matrix = np.lib.format.open_memmap(
            matrix_path, mode="w+", dtype=np.float32,
            shape=(len(texts), first.shape[1]),
        )
        matrix[:len(first)] = first
        matrix.flush()
        start = len(first)
        manifest = {
            "model": model, "digest": digest, "count": len(texts),
            "dimension": first.shape[1], "completed": start,
        }
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"embedded {start:,}/{len(texts):,}", flush=True)
    for position in range(start, len(texts), batch_size):
        stop = min(position + batch_size, len(texts))
        for attempt in range(3):
            try:
                batch = ollama_embed(texts[position:stop], model, url)
                break
            except (TimeoutError, urllib.error.URLError):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
        if batch.shape[1] != manifest["dimension"]:
            raise ValueError("Embedding dimension changed during run")
        matrix[position:stop] = batch
        matrix.flush()
        manifest["completed"] = stop
        temporary = manifest_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for attempt in range(10):
            try:
                temporary.replace(manifest_path)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.2 * (attempt + 1))
        if stop == len(texts) or stop // batch_size % 20 == 0:
            print(f"embedded {stop:,}/{len(texts):,}", flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()
    print(json.dumps(embed(args.directory, args.model, args.url, args.batch_size), indent=2))
