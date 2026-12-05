from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .schema import GUIDELINE, assistant_response


def user_content(worry: str) -> str:
    return f"{GUIDELINE}\n고민 내용: {worry}\n위 가이드를 바탕으로 고민을 요약하고 분석해줘."


def _template(
    tokenizer: Any,
    messages: list[dict[str, str]],
    add_generation_prompt: bool,
    tokenize: bool,
    template_kwargs: dict[str, Any] | None = None,
):
    if getattr(tokenizer, "chat_template", None):
        rendered = tokenizer.apply_chat_template(
            messages,
            tokenize=tokenize,
            add_generation_prompt=add_generation_prompt,
            **(template_kwargs or {}),
        )
        if tokenize and isinstance(rendered, Mapping):
            return rendered["input_ids"]
        return rendered

    text = ""
    for message in messages:
        role = "User" if message["role"] == "user" else "Assistant"
        text += f"{role}:\n{message['content']}\n"
    if add_generation_prompt:
        text += "Assistant:\n"
    return tokenizer.encode(text, add_special_tokens=True) if tokenize else text


def inference_input_ids(
    tokenizer: Any,
    worry: str,
    template_kwargs: dict[str, Any] | None = None,
) -> list[int]:
    messages = [{"role": "user", "content": user_content(worry)}]
    return list(_template(
        tokenizer, messages, add_generation_prompt=True, tokenize=True, template_kwargs=template_kwargs
    ))


def training_example(
    tokenizer: Any,
    record: dict[str, Any],
    max_length: int,
    template_kwargs: dict[str, Any] | None = None,
) -> dict[str, list[int]]:
    prompt_messages = [{"role": "user", "content": user_content(record["worry"])}]
    full_messages = prompt_messages + [{"role": "assistant", "content": assistant_response(record)}]
    prompt_ids = list(_template(
        tokenizer, prompt_messages, add_generation_prompt=True, tokenize=True, template_kwargs=template_kwargs
    ))
    full_ids = list(_template(
        tokenizer, full_messages, add_generation_prompt=False, tokenize=True, template_kwargs=template_kwargs
    ))
    full_ids = full_ids[:max_length]
    prompt_length = min(len(prompt_ids), len(full_ids))
    return {
        "input_ids": full_ids,
        "attention_mask": [1] * len(full_ids),
        "labels": [-100] * prompt_length + full_ids[prompt_length:],
    }
