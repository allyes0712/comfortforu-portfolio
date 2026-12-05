import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.run_worry_quote_full import (
    append_checkpoint, checkpoint_path, finalize, read_checkpoint,
    scan_progress, write_progress,
)


def result(sample_id, rank, quote_id, approved):
    return {
        "sample_id": sample_id, "rank": rank, "quote_id": quote_id,
        "pair_id": f"w{sample_id}-r{rank}-q{quote_id}",
        "validation": {"valid": True},
        "judgment": {"appropriate": approved},
    }


def test_checkpoint_resume_and_final_export(tmp_path):
    (tmp_path / "checkpoints").mkdir()
    worries = [{"sample_id": "a"}, {"sample_id": "b"}]
    for row in (result("a", 1, "3", True), result("a", 2, "4", False),
                result("b", 1, "4", False), result("b", 2, "3", True)):
        append_checkpoint(checkpoint_path(tmp_path, row["sample_id"]), row)
    assert list(read_checkpoint(checkpoint_path(tmp_path, "a"), "a", 2)) == [1, 2]
    counts = scan_progress(tmp_path, worries, 2)
    assert (counts["completed_pairs"], counts["approved_pairs"], counts["completed_worries"]) == (4, 2, 2)
    assert finalize(tmp_path, worries, 2)["approved_pairs"] == 2
    safe = [json.loads(line) for line in (tmp_path / "safe_quote_ids_by_worry.jsonl").read_text(encoding="utf-8").splitlines()]
    assert safe == [
        {"sample_id": "a", "safe_quote_ids": ["3"]},
        {"sample_id": "b", "safe_quote_ids": ["3"]},
    ]


def test_checkpoint_rejects_bad_order_and_path(tmp_path):
    (tmp_path / "checkpoints").mkdir()
    with pytest.raises(ValueError, match="Unsafe"):
        checkpoint_path(tmp_path, "../escape")
    path = checkpoint_path(tmp_path, "a")
    append_checkpoint(path, result("a", 2, "4", False))
    with pytest.raises(ValueError, match="ordered prefix"):
        read_checkpoint(path, "a", 2)


def test_progress_page_and_json(tmp_path):
    progress = {
        "state": "running", "judge_model": "test", "target_worries": 2,
        "target_pairs": 100, "completed_pairs": 20,
        "completed_worries": 0, "approved_pairs": 5, "failed_pairs": 1,
        "active_seconds": 40, "current_worry": "a", "recent_worries": [],
    }
    write_progress(tmp_path, progress)
    saved = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert saved["pairs_per_hour"] == 1800
    assert saved["estimated_remaining_seconds"] is None
    assert '"completed_pairs":20' in (tmp_path / "progress.html").read_text(encoding="utf-8")
