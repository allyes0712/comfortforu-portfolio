"""Explicit v1 compatibility import.

The maintained v1 implementation remains in :mod:`worry_model.schema` so
existing imports and trained adapters continue to work unchanged.
"""

from .schema import (
    GUIDELINE,
    LABELS,
    assistant_response,
    normalize_record,
    parse_list,
    parse_model_response,
    parse_single,
    valid_predictions,
    validate_record,
)

SCHEMA_VERSION = "v1"

__all__ = [
    "GUIDELINE",
    "LABELS",
    "SCHEMA_VERSION",
    "assistant_response",
    "normalize_record",
    "parse_list",
    "parse_model_response",
    "parse_single",
    "valid_predictions",
    "validate_record",
]
