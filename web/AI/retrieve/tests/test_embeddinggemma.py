import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve import embeddinggemma as subject


def test_prompts_distinguish_query_and_document():
    assert subject.prompted("걱정", "query") == "task: search result | query: 걱정"
    assert subject.prompted("걱정", "document") == "title: none | text: 걱정"


def test_resumable_embedding_cache(tmp_path, monkeypatch):
    calls = []

    def fake(texts, *, model, role, url):
        calls.append(list(texts))
        return np.asarray([[1.0, index + 1.0] for index, _ in enumerate(texts)], dtype=np.float32)

    monkeypatch.setattr(subject, "ollama_embed", fake)
    path = tmp_path / "vectors.npy"
    state = subject.embed_to_npy(["a", "b", "c"], path, batch_size=2)
    assert state["completed"] == 3
    assert np.load(path).shape == (3, 2)
    assert calls == [["a", "b"], ["c"]]
    subject.embed_to_npy(["a", "b", "c"], path, batch_size=2)
    assert len(calls) == 2
