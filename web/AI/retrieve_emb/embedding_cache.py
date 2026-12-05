"""Persist case embeddings independently of candidate selection and reranking."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Sequence

import numpy as np


def embedding_cache_path(directory: Path, model: str, texts: Sequence[str]) -> Path:
    payload = json.dumps({"model": model, "texts": list(texts)}, ensure_ascii=False)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]
    return directory / f"case_embeddings_{digest}.npz"


def _checked_matrix(texts: Sequence[str], vectors: np.ndarray) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] != len(texts) or matrix.shape[1] < 1:
        raise ValueError("Embedding shape does not match the input texts")
    if not np.isfinite(matrix).all():
        raise ValueError("Embeddings must be finite")
    return matrix


def save_embeddings(
    path: Path, model: str, texts: Sequence[str], vectors: np.ndarray
) -> None:
    matrix = _checked_matrix(texts, vectors)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("wb") as target:
        np.savez(target, model=model, texts=np.asarray(texts), vectors=matrix)
    temporary.replace(path)


def load_embeddings(path: Path, model: str, texts: Sequence[str]) -> np.ndarray:
    with np.load(path, allow_pickle=False) as cached:
        if str(cached["model"].item()) != model:
            raise ValueError(f"Embedding model differs from cache: {path}")
        if cached["texts"].tolist() != list(texts):
            raise ValueError(f"Embedding input texts differ from cache: {path}")
        return _checked_matrix(texts, cached["vectors"])
