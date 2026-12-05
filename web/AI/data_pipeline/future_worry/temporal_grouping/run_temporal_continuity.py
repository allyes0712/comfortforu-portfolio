#!/usr/bin/env python3
"""Run only the Temporal Continuity branch while preserving shared caches."""
import sys
from run_temporal_similarity_grouping import main

if "--axis" not in sys.argv:
    sys.argv.extend(("--axis", "temporal"))

if __name__ == "__main__":
    raise SystemExit(main())
