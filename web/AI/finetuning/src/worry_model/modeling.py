from __future__ import annotations

from pathlib import Path
from typing import Any


def pretrained_source(model_config: dict[str, Any]) -> str:
    source = str(model_config["name_or_path"])
    if not model_config.get("local_files_only", False) or Path(source).exists():
        return source
    from huggingface_hub import snapshot_download

    return snapshot_download(
        repo_id=source,
        revision=model_config.get("revision"),
        local_files_only=True,
    )


def model_loader(model_config: dict[str, Any]):
    loader = model_config.get("auto_model_class", "causal_lm")
    if loader == "causal_lm":
        from transformers import AutoModelForCausalLM

        return AutoModelForCausalLM
    if loader == "multimodal_lm":
        try:
            from transformers import AutoModelForMultimodalLM
        except (ImportError, AttributeError) as error:
            raise RuntimeError(
                "This model requires a Transformers build with AutoModelForMultimodalLM support. "
                "Gemma 4 checkpoints in the local cache declare transformers 5.5.0.dev0."
            ) from error
        return AutoModelForMultimodalLM
    raise ValueError(f"Unknown model.auto_model_class: {loader}")


def load_tokenizer(model_config: dict[str, Any]):
    from transformers import AutoTokenizer

    tokenizer_kwargs = dict(model_config.get("tokenizer_kwargs", {}))
    tokenizer = AutoTokenizer.from_pretrained(
        pretrained_source(model_config),
        trust_remote_code=model_config.get("trust_remote_code", False),
        use_fast=model_config.get("use_fast_tokenizer", True),
        local_files_only=model_config.get("local_files_only", False),
        **tokenizer_kwargs,
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    return tokenizer


def model_kwargs(model_config: dict[str, Any]) -> dict[str, Any]:
    import torch

    kwargs: dict[str, Any] = {
        "trust_remote_code": model_config.get("trust_remote_code", False),
        "local_files_only": model_config.get("local_files_only", False),
    }
    dtype = model_config.get("torch_dtype", "auto")
    kwargs["dtype"] = dtype if dtype == "auto" else getattr(torch, dtype)
    if model_config.get("attn_implementation"):
        kwargs["attn_implementation"] = model_config["attn_implementation"]
    if model_config.get("device_map"):
        kwargs["device_map"] = model_config["device_map"]
    if model_config.get("load_in_4bit", False):
        from transformers import BitsAndBytesConfig

        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type=model_config.get("bnb_4bit_quant_type", "nf4"),
            bnb_4bit_use_double_quant=model_config.get("bnb_4bit_use_double_quant", True),
            bnb_4bit_compute_dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16,
        )
    return kwargs


def load_training_model(model_config: dict[str, Any], experiment: dict[str, Any]):
    from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training
    auto_model = model_loader(model_config)
    model = auto_model.from_pretrained(pretrained_source(model_config), **model_kwargs(model_config))
    model.config._name_or_path = str(model_config["name_or_path"])
    if model_config.get("load_in_4bit", False):
        model = prepare_model_for_kbit_training(model)
    if experiment.get("gradient_checkpointing", True):
        model.gradient_checkpointing_enable()
        model.config.use_cache = False

    target_modules = experiment.get("target_modules", "all-linear")
    lora = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=experiment.get("r", 16),
        lora_alpha=experiment.get("lora_alpha", experiment.get("r", 16)),
        lora_dropout=experiment.get("lora_dropout", 0.0),
        bias=experiment.get("bias", "none"),
        target_modules=target_modules,
    )
    return get_peft_model(model, lora)


def load_adapter(adapter_path: str, model_config: dict[str, Any]):
    from peft import PeftConfig, PeftModel
    from transformers import AutoTokenizer

    peft_config = PeftConfig.from_pretrained(adapter_path)
    base_name = peft_config.base_model_name_or_path
    tokenizer = AutoTokenizer.from_pretrained(
        adapter_path,
        trust_remote_code=model_config.get("trust_remote_code", False),
        local_files_only=model_config.get("local_files_only", False),
        **dict(model_config.get("tokenizer_kwargs", {})),
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    effective = dict(model_config, name_or_path=base_name)
    auto_model = model_loader(effective)
    model = auto_model.from_pretrained(pretrained_source(effective), **model_kwargs(effective))
    model = PeftModel.from_pretrained(model, adapter_path)
    model.eval()
    return model, tokenizer, base_name
