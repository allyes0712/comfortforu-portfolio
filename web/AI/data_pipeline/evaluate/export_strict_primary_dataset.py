#!/usr/bin/env python3
"""Compatibility entry point for the moved strict-primary exporter."""
from __future__ import annotations

import sys
from pathlib import Path


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
sys.path.insert(0, str(PIPELINE_ROOT))

from worry_generation.filter_primary_matches import *  # noqa: F401,F403,E402
from worry_generation.filter_primary_matches import main  # noqa: E402


if __name__ == '__main__':
    main()
