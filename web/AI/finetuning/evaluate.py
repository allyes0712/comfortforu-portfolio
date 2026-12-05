#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from worry_model.config import load_config, override_model, resolve_path
from worry_model.data import read_records
from worry_model.metrics import summarize
from worry_model.modeling import load_adapter
from worry_model.prompting import inference_input_ids
from worry_model.schema import parse_model_response, valid_predictions


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate one or more PEFT adapters.")
    parser.add_argument("--config", default="configs/base.json")
    parser.add_argument("--model", help="override model settings used while loading adapters")
    parser.add_argument("--adapter", action="append", help="adapter directory; repeatable")
    return parser.parse_args()


def cleanup() -> None:
    import torch

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def adapter_paths(config: dict, explicit: list[str] | None) -> list[Path]:
    if explicit:
        return [Path(path).resolve() for path in explicit]
    root = resolve_path(config, config["output"]["adapter_root"])
    return sorted(path for path in root.glob("*") if (path / "adapter_config.json").exists())


def format_ok(parsed: dict, prediction: dict) -> bool:
    return (
        bool(parsed["case"])
        and 1 <= len(prediction["emotion"]) <= 2
        and 1 <= len(prediction["situation"]) <= 2
        and bool(prediction["solution"])
        and bool(prediction["behavior"])
    )


def case_similarities(config: dict, gold: list[str], predicted: list[str]) -> list[float] | None:
    model_name = config["evaluation"].get("embedding_model")
    if not model_name:
        return None
    import numpy as np
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name)
    gold_vectors = model.encode(gold, normalize_embeddings=True)
    predicted_vectors = model.encode(predicted, normalize_embeddings=True)
    return [float(np.dot(a, b)) for a, b in zip(gold_vectors, predicted_vectors)]


def evaluate_one(config: dict, adapter: Path, records: list[dict]) -> dict:
    import pandas as pd
    import torch
    from tqdm import tqdm

    model, tokenizer, base_name = load_adapter(str(adapter), config["model"])
    device = next(model.parameters()).device
    generation = config["generation"]
    rows = []
    for index, gold in enumerate(tqdm(records, desc=adapter.name)):
        ids = inference_input_ids(
            tokenizer,
            gold["worry"],
            template_kwargs=config["model"].get("chat_template_kwargs"),
        )
        inputs = torch.tensor([ids], dtype=torch.long, device=device)
        kwargs = {
            "max_new_tokens": int(generation.get("max_new_tokens", 256)),
            "do_sample": float(generation.get("temperature", 0.0)) > 0,
            "use_cache": True,
            "pad_token_id": tokenizer.pad_token_id,
        }
        if kwargs["do_sample"]:
            kwargs["temperature"] = float(generation["temperature"])
            kwargs["top_p"] = float(generation.get("top_p", 1.0))

        start = time.perf_counter()
        with torch.inference_mode():
            output = model.generate(input_ids=inputs, attention_mask=torch.ones_like(inputs), **kwargs)
        latency = time.perf_counter() - start
        generated = output[0, inputs.shape[1]:]
        response = tokenizer.decode(generated, skip_special_tokens=True).strip()
        parsed = parse_model_response(response)
        prediction = valid_predictions(parsed)
        generated_count = int(generated.shape[0])
        row = {
            "idx": index, "worry": gold["worry"], "raw_response": response,
            "json_found": parsed["json_found"], "json_parse_success": parsed["json_parse_success"],
            "pred_case": parsed["case"], "latency_sec": latency, "generated_tokens": generated_count,
            "tokens_per_sec": generated_count / latency if latency else 0.0,
        }
        for key in ("emotion", "situation", "solution", "behavior"):
            row[f"gold_{key}"] = gold[key]
            row[f"pred_{key}"] = prediction[key]
        row["gold_case"] = gold["case"]
        row["format_ok"] = format_ok(parsed, prediction)
        row["all_labels_exact"] = (
            set(gold["emotion"]) == set(prediction["emotion"])
            and set(gold["situation"]) == set(prediction["situation"])
            and gold["solution"] == prediction["solution"]
            and gold["behavior"] == prediction["behavior"]
        )
        rows.append(row)

    frame = pd.DataFrame(rows)
    similarities = case_similarities(config, frame["gold_case"].tolist(), frame["pred_case"].tolist())
    metrics = summarize(frame, similarities)
    metrics.update({"model_name": adapter.name, "base_model_name": base_name, "adapter_dir": str(adapter)})

    output_dir = resolve_path(config, config["output"]["evaluation_root"]) / adapter.name
    output_dir.mkdir(parents=True, exist_ok=True)
    saved = frame.copy()
    for column in ("gold_emotion", "pred_emotion", "gold_situation", "pred_situation"):
        saved[column] = saved[column].apply(lambda value: json.dumps(value, ensure_ascii=False))
    saved.to_csv(output_dir / "predictions.csv", index=False, encoding="utf-8-sig")
    with (output_dir / "metrics.json").open("w", encoding="utf-8") as stream:
        json.dump(metrics, stream, ensure_ascii=False, indent=2)
    del model, tokenizer
    cleanup()
    return metrics


def main() -> int:
    import pandas as pd

    args = parse_args()
    config_path = PROJECT_DIR / args.config if not Path(args.config).is_absolute() else Path(args.config)
    config = override_model(load_config(config_path), args.model)
    records = read_records(resolve_path(config, config["data"]["test_file"]))
    max_eval_samples = config["data"].get("max_eval_samples")
    if max_eval_samples:
        records = records[:int(max_eval_samples)]
    adapters = adapter_paths(config, args.adapter)
    if not adapters:
        raise ValueError("No PEFT adapters found")
    metrics = [evaluate_one(config, adapter, records) for adapter in adapters]
    summary = pd.DataFrame(metrics).sort_values("overall_proxy_score", ascending=False)
    root = resolve_path(config, config["output"]["evaluation_root"])
    root.mkdir(parents=True, exist_ok=True)
    summary.to_csv(root / "summary.csv", index=False, encoding="utf-8-sig")
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
