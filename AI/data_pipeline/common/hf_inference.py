from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def pretrained_source(model_config: dict[str, Any]) -> str:
    source = str(model_config["name_or_path"])
    if Path(source).exists() or not model_config.get("local_files_only", False):
        return source

    from huggingface_hub import snapshot_download

    return snapshot_download(
        repo_id=source,
        revision=model_config.get("revision"),
        local_files_only=True,
    )


def extract_json_object(text: str) -> dict[str, Any]:
    start = text.find("{")
    if start < 0:
        raise ValueError("model response does not contain a JSON object")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        character = text[index]
        if escaped:
            escaped = False
            continue
        if character == "\\" and in_string:
            escaped = True
            continue
        if character == '"':
            in_string = not in_string
        elif not in_string and character == "{":
            depth += 1
        elif not in_string and character == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:index + 1])
    raise ValueError("model response contains an incomplete JSON object")


class HFTextGenerator:
    """One reusable local Hugging Face model instance for text-only generation."""

    def __init__(self, model_config: dict[str, Any]):
        self.model_config = dict(model_config)
        self.source = pretrained_source(self.model_config)
        try:
            import torch
            from transformers import AutoModelForMultimodalLM, AutoProcessor
        except (ImportError, AttributeError) as error:
            raise RuntimeError(
                "Gemma 4 requires a Transformers build with AutoModelForMultimodalLM "
                "support (the cached checkpoints declare transformers 5.5.0.dev0)."
            ) from error

        dtype_name = self.model_config.get("dtype", "auto")
        dtype = dtype_name if dtype_name == "auto" else getattr(torch, dtype_name)
        common = {
            "revision": self.model_config.get("revision"),
            "local_files_only": self.model_config.get("local_files_only", False),
            "trust_remote_code": self.model_config.get("trust_remote_code", False),
        }
        common = {key: value for key, value in common.items() if value is not None}
        self.processor = AutoProcessor.from_pretrained(self.source, **common)
        self.model = AutoModelForMultimodalLM.from_pretrained(
            self.source,
            dtype=dtype,
            device_map=self.model_config.get("device_map", "auto"),
            **common,
        )
        self.model.eval()

    @property
    def device(self):
        return next(self.model.parameters()).device

    def _manual_prompt(self, messages: list[dict[str, str]]) -> str:
        chunks = []
        for message in messages:
            role = message["role"].upper()
            chunks.append(f"[{role}]\n{message['content'].strip()}")
        chunks.append("[ASSISTANT]\n")
        return "\n\n".join(chunks)

    def _inputs(self, messages: list[dict[str, str]]):
        template_kwargs = {
            "tokenize": True,
            "return_dict": True,
            "return_tensors": "pt",
            "add_generation_prompt": True,
            "enable_thinking": self.model_config.get("enable_thinking", False),
        }
        try:
            inputs = self.processor.apply_chat_template(messages, **template_kwargs)
        except (AttributeError, ValueError, TypeError):
            inputs = self.processor(
                text=self._manual_prompt(messages),
                return_tensors="pt",
            )
        return inputs.to(self.device)

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_new_tokens: int = 512,
        temperature: float = 0.0,
        top_p: float = 1.0,
        seed: int | None = None,
    ) -> str:
        import torch

        if seed is not None:
            torch.manual_seed(seed)
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(seed)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        inputs = self._inputs(messages)
        prompt_length = inputs["input_ids"].shape[-1]
        generation_kwargs: dict[str, Any] = {
            "max_new_tokens": int(max_new_tokens),
            "do_sample": temperature > 0,
            "pad_token_id": getattr(self.processor.tokenizer, "pad_token_id", None),
        }
        if temperature > 0:
            generation_kwargs.update(temperature=float(temperature), top_p=float(top_p))
        with torch.inference_mode():
            output = self.model.generate(**inputs, **generation_kwargs)
        tokens = output[0, prompt_length:]
        return self.processor.decode(tokens, skip_special_tokens=True).strip()
