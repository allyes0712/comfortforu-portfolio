#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(PIPELINE_ROOT))

from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from worry_model.pipeline import build_prompt, parse_and_validate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a v1/v2 prompt, call the configured local HF model, and validate the response."
    )
    parser.add_argument("--schema-version", choices=("v1", 'v2'), default='v2')
    parser.add_argument("--task", choices=("analysis", "understanding", "intervention"), default="understanding")
    parser.add_argument('--worry', help='original worry text')
    parser.add_argument('--worry-file', type=Path, help='UTF-8 text file containing one worry')
    parser.add_argument("--understanding", type=Path, help="v2 understanding JSON for intervention")
    parser.add_argument("--response-file", type=Path, help="validate an existing response without calling a model")
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--model', help="override models.analysis.name_or_path")
    parser.add_argument('--backend', choices=('hf', 'ollama'), help='override configured backend')
    parser.add_argument('--ollama-url', default="http://localhost:11434/api/generate")
    parser.add_argument('--output', type=Path, help="optional validation-result JSON path")
    parser.add_argument('--print-prompt', action="store_true")
    return parser.parse_args()


def load_worry(args: argparse.Namespace) -> str:
    if args.worry and args.worry_file:
        raise ValueError("Use only one of --worry and --worry-file")
    if args.worry_file:
        return args.worry_file.read_text(encoding='utf-8').strip()
    if args.worry:
        return args.worry.strip()
    raise ValueError("--worry or --worry-file is required")


def load_understanding(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    payload = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(payload, dict):
        raise ValueError("understanding input must be a JSON object")
    return payload


def main() -> int:
    args = parse_args()
    worry = load_worry(args)
    understanding = load_understanding(args.understanding)
    prompt = build_prompt(args.schema_version, args.task, worry, understanding)
    if args.print_prompt:
        print(prompt)

    if args.response_file:
        raw_response = args.response_file.read_text(encoding='utf-8')
    else:
        config = load_pipeline_config(args.config)
        selected_model = model_config(config, "analysis", args.model)
        if args.backend:
            selected_model['backend'] = args.backend
        if selected_model.get('backend', 'hf') == 'ollama':
            selected_model['ollama_url'] = args.ollama_url
        settings = config["worry_analysis"]
        generator = create_text_generator(selected_model)
        raw_response = generator.generate(
            prompt,
            max_new_tokens=int(settings.get("max_new_tokens", 512)),
            temperature=float(settings.get('temperature', 0.0)),
            top_p=float(settings.get('top_p', 1.0)),
        )

    result = parse_and_validate(args.schema_version, args.task, raw_response)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + '\n', encoding='utf-8')
    return 0 if result['valid'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
