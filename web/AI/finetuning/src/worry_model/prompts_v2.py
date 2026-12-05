"""Compatibility exports for prompts moved to AI/data_pipeline/label_extraction."""
from __future__ import annotations

import sys
from pathlib import Path


AI_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AI_ROOT / "data_pipeline"))

from label_extraction.worry_prompts import *  # noqa: F401,F403,E402
