import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb import embed_masked_worries as subject


def test_embed_cache_and_resume(tmp_path, monkeypatch):
    rows = ["같은 걱정", "다른 걱정", "같은 걱정"]
    with (tmp_path / "masked_worries.jsonl").open("w", encoding="utf-8") as target:
        for text in rows:
            target.write(json.dumps({"masked_worry": text}, ensure_ascii=False) + "\n")
    calls = []

    def fake_embed(texts, model, url):
        calls.append(list(texts))
        return np.asarray([[1, 0] for _ in texts], dtype=np.float32)

    monkeypatch.setattr(subject, "ollama_embed", fake_embed)
    result = subject.embed(tmp_path, batch_size=1)
    assert result["count"] == result["completed"] == 2
    assert calls == [["같은 걱정"], ["다른 걱정"]]
    assert np.load(tmp_path / "raw_embeddings.npy").shape == (2, 2)
    subject.embed(tmp_path, batch_size=1)
    assert len(calls) == 2

    with (tmp_path / "masked_worries.jsonl").open("a", encoding="utf-8") as target:
        target.write(json.dumps({"masked_worry": "세 번째"}, ensure_ascii=False) + "\n")
    with pytest.raises(ValueError, match="different texts"):
        subject.embed(tmp_path, batch_size=1)
