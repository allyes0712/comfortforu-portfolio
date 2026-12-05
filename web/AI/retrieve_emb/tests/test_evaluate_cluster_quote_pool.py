import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.evaluate_cluster_quote_pool import retention, top_quote_indices


def test_top_quote_indices_breaks_score_ties_by_quote_id():
    assert top_quote_indices(np.array([0.8, 0.8, 0.7]), ["10", "2", "1"], 2) == [1, 0]


def test_retention_counts_pairs_and_worries_separately():
    known = {"a": {"1", "2"}, "b": {"3"}}
    proposed = {"a": {"2", "4"}, "b": {"4"}}
    result = retention(known, proposed)
    assert result["retained_pairs"] == 1
    assert result["pair_recall"] == 1 / 3
    assert result["worries_with_any_retained_link"] == 1
    assert result["worry_recall"] == 1 / 2
