import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve.render_judge_review import render, render_all


def test_render_embeds_review_rows_and_escapes_script_end(tmp_path):
    run_dir = tmp_path / "judge"
    run_dir.mkdir()
    row = {
        "quote_id": "7",
        "quote": "</script><script>alert(1)</script>",
        "rank": 1,
        "final_score": 0.8,
        "worry": "걱정 원문",
        "judgment": {
            "appropriate": True,
            "reason": "잘 어울림",
            "risk_flags": [],
            "response": "생성된 위로",
        },
    }
    (run_dir / "all_judged_pairs.jsonl").write_text(
        json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (run_dir / "run_config.json").write_text(
        json.dumps({"contract": {"judge_model": "test-model"}}), encoding="utf-8"
    )

    page = render(run_dir).read_text(encoding="utf-8")

    assert page.count("</script>") == 2
    assert "\\u003c/script>" in page
    assert '"worry":"걱정 원문"' in page
    assert '"response":"생성된 위로"' in page
    assert '"model":"test-model"' in page


def test_render_all_includes_failed_pairs(tmp_path):
    run_dir = tmp_path / "judged_top50_N500"
    run_dir.mkdir()
    approved = {
        "quote_id": "1", "quote": "명언", "rank": 1, "worry": "걱정",
        "judgment": {"appropriate": True, "reason": "적절", "response": "위로"},
    }
    failed = {
        "quote_id": "1", "quote": "명언", "rank": 2, "worry": "다른 걱정",
        "judgment": None,
        "validation": {"valid": False, "errors": ["response must contain the exact quote"]},
    }
    (run_dir / "all_judged_pairs.jsonl").write_text(
        json.dumps(approved, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (run_dir / "failures.jsonl").write_text(
        json.dumps(failed, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    assert render_all(tmp_path) == [run_dir / "review.html"]
    page = (run_dir / "review.html").read_text(encoding="utf-8")
    assert '"run_name":"judged_top50_N500"' in page
    assert '"status":"approved"' in page
    assert '"status":"failed"' in page
    assert "response must contain the exact quote" in page
