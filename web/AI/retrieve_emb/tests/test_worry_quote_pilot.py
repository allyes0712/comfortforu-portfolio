import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.build_worry_quote_pilot import select_worries
from retrieve_emb.judge_worry_quote_pilot import validate_pairs


def test_stratified_selection_is_deterministic_and_balanced():
    worries = [
        {"sample_id": str(index), "predicted_situation_primary": "자아" if index < 10 else "관계"}
        for index in range(20)
    ]
    first = select_worries(worries, 6, 3407)
    second = select_worries(worries, 6, 3407)
    assert first == second
    assert len({row["sample_id"] for row in first}) == 6
    assert {label: sum(row["predicted_situation_primary"] == label for row in first)
            for label in ("자아", "관계")} == {"자아": 3, "관계": 3}


def test_pilot_pairs_require_complete_per_worry_ranks():
    pairs = [
        {"pair_id": f"w{worry}-r{rank}", "sample_id": worry, "rank": rank}
        for worry in ("a", "b") for rank in (1, 2)
    ]
    assert validate_pairs(pairs) == (2, 2)
    with pytest.raises(ValueError, match="complete"):
        validate_pairs(pairs[:-1])
