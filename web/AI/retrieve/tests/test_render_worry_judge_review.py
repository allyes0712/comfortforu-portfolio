import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve.render_worry_judge_review import group_results, render


def row(sample_id, quote_id, rank, approved):
    return {
        "pair_id": f"w{sample_id}-r{rank}-q{quote_id}",
        "sample_id": sample_id,
        "worry": "걱정 원문",
        "summary": "걱정 요약",
        "worry_labels": {"situation": ["자아"]},
        "quote_id": quote_id,
        "quote": f"명언 {quote_id}",
        "rank": rank,
        "validation": {"valid": True},
        "judgment": {"appropriate": approved, "reason": "근거", "risk_flags": [], "response": "위로" if approved else None},
    }


def test_groups_include_zero_approval_and_sort_by_rank():
    groups = group_results([
        row("b", "2", 2, False), row("a", "3", 1, True), row("b", "1", 1, False),
    ])
    assert [group["sample_id"] for group in groups] == ["a", "b"]
    assert [group["approved_count"] for group in groups] == [1, 0]
    assert [item["rank"] for item in groups[1]["candidates"]] == [1, 2]


def test_duplicate_pair_rejected():
    pair = row("a", "1", 1, True)
    with pytest.raises(ValueError, match="Duplicate"):
        group_results([pair, pair])


def test_render_embeds_safe_json(tmp_path):
    pair = row("a", "1", 1, True)
    pair["worry"] = "</script><script>alert(1)</script>"
    (tmp_path / "all_judged_pairs.jsonl").write_text(
        json.dumps(pair, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    output = render(tmp_path)
    page = output.read_text(encoding="utf-8")
    assert "review-data" in page
    assert "</script><script>alert(1)</script>" not in page
    assert "\\u003c/script>" in page
