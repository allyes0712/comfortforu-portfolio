from __future__ import annotations

from typing import Any

from .hf_inference import HFTextGenerator
from .ollama_inference import OllamaTextGenerator


def create_text_generator(model_config: dict[str, Any]):
    backend = str(model_config.get("backend", "hf")).lower()
    if backend == "hf":
        return HFTextGenerator(model_config)
    if backend == "ollama":
        return OllamaTextGenerator(model_config)
    raise ValueError(f"Unsupported inference backend: {backend}")
