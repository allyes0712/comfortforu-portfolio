import sys
import unittest
from pathlib import Path
from unittest.mock import patch


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE_ROOT / "worry_generation"))

import run_pipeline


class WorryGenerationPipelineTests(unittest.TestCase):
    def test_forwards_all_arguments_to_generation_stage(self):
        with patch.object(run_pipeline.subprocess, "run") as mocked:
            mocked.return_value.returncode = 7
            result = run_pipeline.main(["--resume", "--max-samples", "2"])

        self.assertEqual(result, 7)
        command = mocked.call_args.args[0]
        self.assertEqual(command[:4], [sys.executable, "-X", "utf8", str(run_pipeline.GENERATOR)])
        self.assertEqual(command[4:], ["--resume", "--max-samples", "2"])
        self.assertEqual(mocked.call_args.kwargs, {"check": False})


if __name__ == "__main__":
    unittest.main()
