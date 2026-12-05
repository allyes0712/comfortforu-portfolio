#!/usr/bin/env python3
"""Run the Worry generation stage only.

Run label_extraction/run_worry_labeling.py separately after generation.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Sequence


HERE = Path(__file__).resolve().parent
GENERATOR = HERE / "persona_situation_panel.py"


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(argv if argv is not None else sys.argv[1:])
    generation = subprocess.run(
        [sys.executable, '-X', 'utf8', str(GENERATOR), *arguments],
        check=False,
    )
    return generation.returncode


if __name__ == '__main__':
    raise SystemExit(main())
