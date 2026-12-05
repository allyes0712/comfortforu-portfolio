import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.compare_multiview_clusters import (
    combined_features,
    label_block,
    primary_situation_purity,
)


def test_label_blocks_and_soft_weights():
    summary = np.array([[1, 0], [0, 1]], dtype=np.float32)
    situation = label_block([{"가족"}, {"돈/경제"}])
    emotion = label_block([{"불안"}, {"불안", "슬픔"}])
    features = combined_features(summary, situation, emotion, 0.15, 0.05)
    assert features.shape == (2, 6)
    np.testing.assert_allclose(np.linalg.norm(features, axis=1), 1)
    with pytest.raises(ValueError, match="sum"):
        combined_features(summary, situation, emotion, 0.8, 0.3)


def test_primary_situation_purity():
    worries = [
        {"predicted_situation_primary": "가족"},
        {"predicted_situation_primary": "가족"},
        {"predicted_situation_primary": "자아"},
    ]
    assert primary_situation_purity(np.array([0, 0, 1]), worries) == 1
    assert primary_situation_purity(np.array([0, 0, 0]), worries) == 2 / 3
