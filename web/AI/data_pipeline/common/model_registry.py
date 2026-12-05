from __future__ import annotations

import json
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PIPELINE_ROOT / "configs" / "gemma4.json"


def load_pipeline_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    config_path = Path(path).expanduser().resolve()
    with config_path.open("r", encoding="utf-8") as stream:
        config = json.load(stream)
    for section in ("models", "worry_generation", "worry_analysis"):
        if section not in config:
            raise ValueError(f"Missing pipeline config section: {section}")
    config["_config_path"] = str(config_path)
    config["_config_dir"] = str(config_path.parent)
    return config


def resolve_config_path(config: dict[str, Any], value: str | Path) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return (Path(config["_config_dir"]) / path).resolve()


def model_config(config: dict[str, Any], role: str, override: str | None = None) -> dict[str, Any]:
    if role not in config["models"]:
        raise ValueError(f"Unknown model role: {role}")
    selected = dict(config["models"][role])
    if override:
        selected["name_or_path"] = override
        selected.pop("revision", None)
    return selected
