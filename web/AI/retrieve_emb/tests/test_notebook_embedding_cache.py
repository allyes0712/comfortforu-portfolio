import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.embedding_cache import (
    embedding_cache_path,
    load_embeddings,
    save_embeddings,
)


def test_notebook_saves_session_vectors_then_loads_disk_cache(tmp_path):
    notebook = json.loads(
        (Path(__file__).resolve().parents[1] / "inspect_quote_worry_candidates.ipynb")
        .read_text(encoding="utf-8")
    )
    source = "".join(next(
        cell["source"] for cell in notebook["cells"] if cell.get("id") == "9a6b9d3f"
    ))
    scope = {
        "worries": [{"case": "worry case"}],
        "quotes": [{"case": "quote case"}],
        "context": lambda row: row["case"],
        "OUTPUT_DIR": tmp_path,
        "vector_by_text": {
            "worry case": np.array([1, 0], dtype=np.float32),
            "quote case": np.array([0, 1], dtype=np.float32),
        },
        "embedding_cache_path": embedding_cache_path,
        "load_embeddings": load_embeddings,
        "save_embeddings": save_embeddings,
        "np": np,
        "json": json,
    }

    exec(source, scope)
    cache = scope["EMBEDDING_CACHE_PATH"]
    assert cache.exists()
    np.testing.assert_array_equal(scope["worry_matrix"], [[1, 0]])

    scope.pop("vector_by_text")
    exec(source, scope)
    np.testing.assert_array_equal(scope["worry_matrix"], [[1, 0]])
