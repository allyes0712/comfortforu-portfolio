import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.build_embeddinggemma_index import merge_safe_links, write_embedding_index


def test_merge_drops_only_worries_without_approved_quotes():
    worries = [
        {"sample_id": "a", "worry": "A"},
        {"sample_id": "b", "worry": "B"},
    ]
    links = [
        {"sample_id": "a", "safe_quote_ids": ["1"]},
        {"sample_id": "b", "safe_quote_ids": []},
    ]
    kept, dropped = merge_safe_links(worries, links, {"1"})
    assert kept == [{"sample_id": "a", "worry": "A", "safe_quote_ids": ["1"]}]
    assert dropped == [{"sample_id": "b", "reason": "no_approved_quote", "worry": "B"}]


def test_merge_rejects_unknown_quote():
    with pytest.raises(ValueError, match="Unknown"):
        merge_safe_links(
            [{"sample_id": "a", "worry": "A"}],
            [{"sample_id": "a", "safe_quote_ids": ["missing"]}],
            {"1"},
        )


def test_embedding_index_contains_both_directions(tmp_path):
    state = write_embedding_index(tmp_path / "index.json", ["w2", "w1"])
    value = __import__("json").loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert state == {"path": "index.json", "count": 2}
    assert value["row_to_id"] == ["w2", "w1"]
    assert value["id_to_row"] == {"w2": 0, "w1": 1}


def test_embedding_index_rejects_duplicate_ids(tmp_path):
    with pytest.raises(ValueError, match="unique"):
        write_embedding_index(tmp_path / "index.json", ["same", "same"])
