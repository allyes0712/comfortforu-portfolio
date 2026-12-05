import tempfile
import unittest
from pathlib import Path

import pandas as pd


AI_ROOT = Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(AI_ROOT / "data_pipeline" / "label_extraction" / "tools"))

from prepare_training import canonical_rows


class PrepareTrainingTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_exact_worries(self):
        row = {
            "worry": "지쳤다.",
            "case": "휴식이 필요한 상태다.",
            "emotion": '["무기력"]',
            "situation": '["슬럼프/번아웃"]',
            "behavior": "STOP",
            "solution": "Psychological Relief",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "labeled.csv"
            pd.DataFrame([row, row]).to_csv(path, index=False)
            rows, duplicates = canonical_rows(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(duplicates, 1)
        self.assertEqual(rows[0]["emotion"], '["무기력"]')


if __name__ == "__main__":
    unittest.main()
