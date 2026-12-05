from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


REQUIRED_SECTIONS = ("model", "data", "training", "experiments", "output", "generation")


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path).resolve()
    with config_path.open("r", encoding="utf-8") as stream:
        config = json.load(stream)

    missing = [section for section in REQUIRED_SECTIONS if section not in config]
    if missing:
        raise ValueError(f"Missing config sections: {', '.join(missing)}")

    config = copy.deepcopy(config)
    config["_config_path"] = str(config_path)
    config["_config_dir"] = str(config_path.parent)
    return config


def resolve_path(config: dict[str, Any], value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (Path(config["_config_dir"]) / path).resolve()


def override_model(config: dict[str, Any], model_name: str | None) -> dict[str, Any]:
    result = copy.deepcopy(config)
    if model_name:
        result["model"]["name_or_path"] = model_name
    return result


def save_resolved_config(config: dict[str, Any], path: str | Path) -> None:
    serializable = {key: value for key, value in config.items() if not key.startswith("_")}
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as stream:
        json.dump(serializable, stream, ensure_ascii=False, indent=2)
