import ast
import json
import unittest
from pathlib import Path


class DualAxisAnnotationNotebookTests(unittest.TestCase):
    def test_notebook_is_valid_and_code_cells_parse(self):
        path = Path(__file__).resolve().parents[1] / "future_worry" / "temporal_grouping" / "analyze_dual_axis_annotations.ipynb"
        notebook = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(notebook["nbformat"], 4)
        code = ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]
        self.assertGreaterEqual(len(code), 8)
        for source in code:
            ast.parse(source)
        joined = "\n".join(code)
        for expected in ("weighted_kappa", "spearman", "precision_score2", "human_temporal_score", "human_composition_score", "judge_temporal_score", "judge_composition_score"):
            self.assertIn(expected, joined)


if __name__ == "__main__":
    unittest.main()
