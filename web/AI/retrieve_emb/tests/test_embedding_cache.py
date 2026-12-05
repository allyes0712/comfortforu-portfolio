import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.embedding_cache import (
    embedding_cache_path,
    load_embeddings,
    save_embeddings,
)


def test_embedding_cache_round_trip_and_key(tmp_path):
    texts = ["첫 걱정", "quote case"]
    vectors = np.array([[1, 0], [0, 1]], dtype=np.float32)
    path = embedding_cache_path(tmp_path, "model:v1", texts)

    save_embeddings(path, "model:v1", texts, vectors)

    np.testing.assert_array_equal(load_embeddings(path, "model:v1", texts), vectors)
    assert embedding_cache_path(tmp_path, "model:v2", texts) != path
    assert embedding_cache_path(tmp_path, "model:v1", texts[::-1]) != path
    with pytest.raises(ValueError, match="model differs"):
        load_embeddings(path, "model:v2", texts)
    with pytest.raises(ValueError, match="texts differ"):
        load_embeddings(path, "model:v1", texts[::-1])


def test_embedding_cache_rejects_invalid_matrix(tmp_path):
    with pytest.raises(ValueError, match="shape"):
        save_embeddings(tmp_path / "bad.npz", "model", ["one"], np.zeros((2, 3)))
    with pytest.raises(ValueError, match="finite"):
        save_embeddings(tmp_path / "bad.npz", "model", ["one"], np.array([[np.nan]]))
