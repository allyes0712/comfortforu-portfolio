#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gc
import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR / "src"))

from worry_model.config import load_config, override_model, resolve_path, save_resolved_config
from worry_model.data import training_dataset
from worry_model.modeling import load_tokenizer, load_training_model


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run model-agnostic LoRA experiments.")
    parser.add_argument("--config", default="configs/base.json")
    parser.add_argument("--model", help="override model.name_or_path")
    parser.add_argument("--experiment", action="append", help="run only named experiment; repeatable")
    parser.add_argument("--force", action="store_true", help="train even if an adapter already exists")
    return parser.parse_args()


def cleanup() -> None:
    import torch

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def precision_flags(value: str) -> tuple[bool, bool]:
    import torch

    if value == "fp32":
        return False, False
    if value == "fp16":
        return True, False
    if value == "bf16":
        return False, True
    bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    return torch.cuda.is_available() and not bf16, bf16


def run(config: dict, experiment: dict, force: bool) -> None:
    import torch
    from transformers import DataCollatorForSeq2Seq, Trainer, TrainingArguments, set_seed

    name = experiment["name"]
    output_root = resolve_path(config, config["output"]["training_root"])
    adapter_root = resolve_path(config, config["output"]["adapter_root"])
    output_dir = output_root / name
    adapter_dir = adapter_root / name
    if (adapter_dir / "adapter_config.json").exists() and not force:
        print(f"[SKIP] {name}: {adapter_dir} already exists")
        return

    seed = int(config["training"].get("seed", 3407))
    set_seed(seed)
    tokenizer = load_tokenizer(config["model"])
    dataset = training_dataset(
        resolve_path(config, config["data"]["train_file"]),
        tokenizer,
        max_length=int(config["data"].get("max_length", 2048)),
        max_worry_chars=config["data"].get("max_worry_chars"),
        template_kwargs=config["model"].get("chat_template_kwargs"),
    )
    max_train_samples = config["data"].get("max_train_samples")
    if max_train_samples:
        dataset = dataset.select(range(min(int(max_train_samples), len(dataset))))
    model = load_training_model(config["model"], experiment)
    model.print_trainable_parameters()

    fp16, bf16 = precision_flags(config["training"].get("precision", "auto"))
    settings = config["training"]
    arguments = TrainingArguments(
        output_dir=str(output_dir),
        per_device_train_batch_size=int(settings.get("per_device_train_batch_size", 2)),
        gradient_accumulation_steps=int(settings.get("gradient_accumulation_steps", 8)),
        learning_rate=float(settings.get("learning_rate", 2e-4)),
        warmup_steps=int(settings.get("warmup_steps", 100)),
        max_steps=int(settings.get("max_steps", -1)),
        num_train_epochs=float(settings.get("num_train_epochs", 1.0)),
        logging_steps=int(settings.get("logging_steps", 10)),
        save_steps=int(settings.get("save_steps", 500)),
        save_total_limit=int(settings.get("save_total_limit", 2)),
        weight_decay=float(settings.get("weight_decay", 0.01)),
        lr_scheduler_type=settings.get("lr_scheduler_type", "linear"),
        optim=settings.get("optim", "adamw_torch"),
        fp16=fp16,
        bf16=bf16,
        seed=seed,
        report_to=settings.get("report_to", "none"),
        remove_unused_columns=False,
    )
    collator = DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True, return_tensors="pt")
    trainer = Trainer(model=model, args=arguments, train_dataset=dataset, data_collator=collator)

    print(f"[START] {name} | model={config['model']['name_or_path']} | rows={len(dataset)}")
    result = trainer.train(resume_from_checkpoint=settings.get("resume_from_checkpoint"))
    adapter_dir.mkdir(parents=True, exist_ok=True)
    trainer.model.save_pretrained(adapter_dir)
    tokenizer.save_pretrained(adapter_dir)
    save_resolved_config(config, adapter_dir / "config.json")
    with (adapter_dir / "run_meta.json").open("w", encoding="utf-8") as stream:
        json.dump(
            {"experiment": experiment, "train_metrics": result.metrics, "base_model": config["model"]["name_or_path"]},
            stream, ensure_ascii=False, indent=2,
        )
    print(f"[DONE] {name}: {adapter_dir}")

    del trainer, model, tokenizer, dataset
    cleanup()


def main() -> int:
    args = parse_args()
    config = override_model(load_config(PROJECT_DIR / args.config if not Path(args.config).is_absolute() else args.config), args.model)
    selected = set(args.experiment or [])
    experiments = [item for item in config["experiments"] if not selected or item["name"] in selected]
    if not experiments:
        raise ValueError(f"No matching experiments: {sorted(selected)}")
    for experiment in experiments:
        try:
            run(config, experiment, args.force)
        except Exception as error:
            print(f"[ERROR] {experiment['name']}: {error}", file=sys.stderr)
            cleanup()
            if config["training"].get("fail_fast", True):
                raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
