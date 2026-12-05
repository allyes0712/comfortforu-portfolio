import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.cluster_worries import coverage_counts, summarize_cluster


def test_coverage_counts_include_failures_as_exposed(tmp_path):
    completed = [
        {"sample_id": "a", "judgment": {"appropriate": True}},
        {"sample_id": "b", "judgment": {"appropriate": False}},
    ]
    failed = [{"sample_id": "b", "judgment": None}]
    (tmp_path / "all_judged_pairs.jsonl").write_text(
        "\n".join(json.dumps(row) for row in completed) + "\n", encoding="utf-8"
    )
    (tmp_path / "failures.jsonl").write_text(
        json.dumps(failed[0]) + "\n", encoding="utf-8"
    )

    exposed, approved = coverage_counts(tmp_path, {"a", "b", "c"})

    assert exposed == Counter({"b": 2, "a": 1})
    assert approved == Counter({"a": 1})


def test_summary_separates_unexposed_and_unapproved():
    worries = [
        {"sample_id": "a", "worry": "first", "summary": "first", "predicted_situation_primary": "자아"},
        {"sample_id": "b", "worry": "second", "summary": "second", "predicted_situation_primary": "일"},
        {"sample_id": "c", "worry": "third", "summary": "third", "predicted_situation_primary": "자아"},
    ]
    vectors = np.array([[1, 0], [0.8, 0.6], [0.6, 0.8]], dtype=np.float32)
    result = summarize_cluster(
        0, np.array([0, 1, 2]), vectors, np.array([1, 0]), worries,
        Counter({"a": 2, "b": 1}), Counter({"a": 1}),
    )

    assert result["size"] == 3
    assert result["exposed"] == 2
    assert result["exposed_unapproved"] == 1
    assert result["unexposed"] == 1
    assert result["approved_worries"] == 1
    assert result["unexposed_examples"][0]["sample_id"] == "c"
