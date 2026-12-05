"""EmbeddingGemma retrieval prompts and resumable Ollama embedding storage."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

import numpy as np


MODEL = "embeddinggemma-android-q4:latest"
QUERY_PREFIX = "task: search result | query: "
DOCUMENT_PREFIX = "title: none | text: "


def prompted(text: str, role: str) -> str:
    value = str(text).strip()
    if not value:
        raise ValueError("Embedding text must be nonempty")
    if role == "query":
        return QUERY_PREFIX + value
    if role == "document":
        return DOCUMENT_PREFIX + value
    raise ValueError("Embedding role must be query or document")


def text_digest(texts: list[str], model: str, role: str) -> str:
    payload = {"model": model, "role": role, "texts": texts}
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def ollama_embed(
    texts: list[str],
    *,
    model: str = MODEL,
    role: str,
    url: str = "http://127.0.0.1:11434",
) -> np.ndarray:
    inputs = [prompted(text, role) for text in texts]
    body = json.dumps({"model": model, "input": inputs, "truncate": True}).encode("utf-8")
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
                ollama_embed(texts[:middle], model=model, role=role, url=url),
                ollama_embed(texts[middle:], model=model, role=role, url=url),
            ))
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Ollama embedding failed ({error.code}): {detail}") from error
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] != len(texts) or not np.isfinite(matrix).all():
        raise ValueError("Ollama returned invalid embeddings")
    norms = np.linalg.norm(matrix, axis=1)
    if not np.all(norms > 0):
        raise ValueError("Ollama returned zero embeddings")
    return matrix / norms[:, None]


def _atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.2 * (attempt + 1))


def embed_to_npy(
    texts: list[str],
    matrix_path: Path,
    *,
    model: str = MODEL,
    role: str = "document",
    url: str = "http://127.0.0.1:11434",
    batch_size: int = 64,
) -> dict:
    if not texts or any(not str(text).strip() for text in texts):
        raise ValueError("Embedding inputs must be a nonempty list of nonempty texts")
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    matrix_path.parent.mkdir(parents=True, exist_ok=True)
    state_path = matrix_path.with_suffix(".json")
    digest = text_digest(texts, model, role)
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        expected = {"model": model, "role": role, "digest": digest, "count": len(texts)}
        if any(state.get(key) != value for key, value in expected.items()):
            raise ValueError(f"Embedding state belongs to different inputs: {state_path}")
        matrix = np.load(matrix_path, mmap_mode="r+")
        if matrix.shape != (len(texts), state["dimension"]):
            raise ValueError(f"Embedding matrix shape differs from state: {matrix_path}")
        start = int(state["completed"])
    else:
        if matrix_path.exists():
            raise ValueError(f"Embedding matrix exists without state: {matrix_path}")
        first = ollama_embed(texts[:batch_size], model=model, role=role, url=url)
        matrix = np.lib.format.open_memmap(
            matrix_path, mode="w+", dtype=np.float32,
            shape=(len(texts), first.shape[1]),
        )
        matrix[:len(first)] = first
        matrix.flush()
        start = len(first)
        state = {
            "model": model, "role": role, "digest": digest,
            "count": len(texts), "dimension": first.shape[1], "completed": start,
        }
        _atomic_json(state_path, state)
        print(f"{matrix_path.name}: {start:,}/{len(texts):,}", flush=True)
    for position in range(start, len(texts), batch_size):
        stop = min(position + batch_size, len(texts))
        for attempt in range(3):
            try:
                batch = ollama_embed(
                    texts[position:stop], model=model, role=role, url=url,
                )
                break
            except (TimeoutError, urllib.error.URLError):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
        if batch.shape[1] != state["dimension"]:
            raise ValueError("Embedding dimension changed during run")
        matrix[position:stop] = batch
        matrix.flush()
        state["completed"] = stop
        _atomic_json(state_path, state)
        if stop == len(texts) or stop // batch_size % 10 == 0:
            print(f"{matrix_path.name}: {stop:,}/{len(texts):,}", flush=True)
    return state
