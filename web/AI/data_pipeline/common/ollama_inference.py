from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OllamaTextGenerator:
    """Ollama implementation with the same generate interface as HFTextGenerator."""

    def __init__(self, model_config: dict[str, Any]):
        self.model_config = dict(model_config)
        self.model = str(self.model_config["name_or_path"])
        self.url = str(
            self.model_config.get("ollama_url", "http://127.0.0.1:11434/api/generate")
        )
        self.timeout = float(self.model_config.get("timeout_seconds", 600))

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
        options: dict[str, Any] = {
            "num_predict": int(max_new_tokens),
            "temperature": float(temperature),
            "top_p": float(top_p),
        }
        if self.model_config.get("num_ctx"):
            options["num_ctx"] = int(self.model_config["num_ctx"])
        if seed is not None:
            options["seed"] = int(seed)

        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "format": "json",
            "think": bool(self.model_config.get("enable_thinking", False)),
            "stream": False,
            "keep_alive": self.model_config.get("keep_alive", "30m"),
            "options": options,
        }
        if system:
            payload["system"] = system

        request = Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP {error.code}: {detail}") from error
        except URLError as error:
            raise RuntimeError(f"Cannot connect to Ollama at {self.url}: {error.reason}") from error

        if body.get("error"):
            raise RuntimeError(f"Ollama error: {body['error']}")
        text = str(body.get("response") or "").strip()
        if not text:
            raise RuntimeError("Ollama returned an empty response")
        return text
