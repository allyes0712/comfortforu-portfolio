#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.metadata
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen


AI_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(AI_ROOT))

from common.hf_inference import pretrained_source
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config


def check_ollama(selected: dict) -> str:
    endpoint = str(selected.get("ollama_url", "http://127.0.0.1:11434/api/generate"))
    parsed = urlsplit(endpoint)
    tags_url = urlunsplit((parsed.scheme, parsed.netloc, "/api/tags", "", ""))
    with urlopen(tags_url, timeout=5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    expected = str(selected["name_or_path"])
    match = next((item for item in payload.get("models", []) if item.get("name") == expected), None)
    if match is None:
        raise RuntimeError(f"Ollama model is not installed: {expected}")
    details = match.get("details", {})
    return (
        f"{expected} format={details.get('format', '?')} "
        f"parameters={details.get('parameter_size', '?')} "
        f"quantization={details.get('quantization_level', '?')} "
        f"size={int(match.get('size', 0)) / 10**9:.1f}GB"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Gemma 4 cache and runtime compatibility without loading weights.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--only", choices=("all", "inference", "finetuning"), default="all")
    args = parser.parse_args()
    config = load_pipeline_config(args.config)
    failed = False

    if args.only != "finetuning":
        for role in ("generation", "analysis"):
            selected = model_config(config, role)
            try:
                if selected.get("backend", "hf") == "ollama":
                    print(f"[OK] {role}: {check_ollama(selected)}")
                else:
                    source = Path(pretrained_source(selected))
                    checkpoint = json.loads((source / "config.json").read_text(encoding="utf-8"))
                    weights = sorted(source.glob("*.safetensors"))
                    size = sum(path.stat().st_size for path in weights)
                    print(
                        f"[OK] {role}: {selected['name_or_path']}@{selected.get('revision', 'main')} "
                        f"model_type={checkpoint.get('model_type')} weights={len(weights)} size={size / 2**30:.1f}GiB"
                    )
            except Exception as error:
                failed = True
                print(f"[FAIL] {role}: {error}", file=sys.stderr)

    if args.only != "inference":
        selected = config["models"]["finetuning"]
        finetuning_config = {
            **selected,
            "local_files_only": True,
        }
        try:
            source = Path(pretrained_source(finetuning_config))
            checkpoint = json.loads((source / "config.json").read_text(encoding="utf-8"))
            weights = sorted(source.glob("*.safetensors"))
            size = sum(path.stat().st_size for path in weights)
            print(
                f"[OK] finetuning: {selected['name_or_path']}@{selected.get('revision', 'main')} "
                f"model_type={checkpoint.get('model_type')} weights={len(weights)} size={size / 2**30:.1f}GiB"
            )
        except Exception as error:
            failed = True
            print(f"[FAIL] finetuning: {error}", file=sys.stderr)

        try:
            version = importlib.metadata.version("transformers")
            import transformers

            supported = hasattr(transformers, "AutoModelForMultimodalLM")
            print(f"[{'OK' if supported else 'FAIL'}] transformers={version} AutoModelForMultimodalLM={supported}")
            failed = failed or not supported
        except Exception as error:
            failed = True
            print(f"[FAIL] transformers runtime: {error}", file=sys.stderr)
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
