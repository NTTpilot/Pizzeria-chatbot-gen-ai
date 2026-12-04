"""Thin LLM clients (standard library only). Backends: 'ollama' (local / Colab) and 'openai' (any
OpenAI-compatible server: Groq, OpenRouter, vLLM, LM Studio...). Configure with environment variables."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional

DEFAULT_MODEL = "qwen2.5:7b"


class LLMError(RuntimeError):
    """The model could not be reached or answered with something unusable."""


@dataclass
class LLMResponse:
    text: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    latency_s: float = 0.0


# Handles post json.
def post_json(url: str, payload: dict, headers: Optional[Dict[str, str]] = None,
              timeout: int = 600, retries: int = 6) -> dict:
    body = json.dumps(payload).encode("utf-8")
    head = {"Content-Type": "application/json", "User-Agent": "pizzabot/1.0", **(headers or {})}
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=head, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < retries:
                try:
                    wait = float(e.headers.get("retry-after"))
                except (TypeError, ValueError):
                    wait = 2.0 ** attempt
                time.sleep(min(wait, 60))
                continue
            detail = e.read().decode("utf-8", "replace")[:500]
            raise LLMError(f"HTTP {e.code} from {url}: {detail}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            raise LLMError(f"Cannot reach {url}: {e}. Is the model server running?") from e
    raise LLMError(f"No answer from {url}")


class OllamaClient:
    backend = "ollama"

    # Initializes a new OllamaClient instance.
    def __init__(self, model: str = DEFAULT_MODEL, host: str = "http://localhost:11434", num_ctx: int = 16384):

        self.model, self.host, self.num_ctx = model, host.rstrip("/"), num_ctx

    # Handles chat.
    def chat(self, messages: List[dict], json_mode: bool = False, max_tokens: int = 800) -> LLMResponse:
        payload = {"model": self.model, "messages": messages, "stream": False,
                   "options": {"temperature": 0, "seed": 42, "num_ctx": self.num_ctx, "num_predict": max_tokens}}
        if json_mode:
            payload["format"] = "json"
        t = time.perf_counter()
        d = post_json(f"{self.host}/api/chat", payload)
        if "message" not in d:
            raise LLMError(f"Unexpected Ollama reply: {str(d)[:300]}")
        return LLMResponse(d["message"].get("content", ""), d.get("prompt_eval_count"), d.get("eval_count"),
                           time.perf_counter() - t)


class OpenAICompatClient:
    backend = "openai"

    # Initializes a new OpenAICompatClient instance.
    def __init__(self, model: str, base_url: str, api_key: str = ""):
        self.model, self.base_url, self.api_key = model, base_url.rstrip("/"), api_key

    # Handles chat.
    def chat(self, messages: List[dict], json_mode: bool = False, max_tokens: int = 800) -> LLMResponse:
        payload = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        head = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        t = time.perf_counter()
        d = post_json(f"{self.base_url}/chat/completions", payload, head)
        try:
            text = d["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"Unexpected reply: {str(d)[:300]}") from e
        u = d.get("usage") or {}
        return LLMResponse(text, u.get("prompt_tokens"), u.get("completion_tokens"), time.perf_counter() - t)


# Creates or computes llm.
def make_llm(model: Optional[str] = None, backend: Optional[str] = None):
    backend = (backend or os.environ.get("LLM_BACKEND", "ollama")).lower()
    model = model or os.environ.get("LLM_MODEL")
    if backend == "ollama":
        return OllamaClient(model or DEFAULT_MODEL, os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434"),
                            int(os.environ.get("LLM_NUM_CTX", "16384")))
    if backend == "openai":
        base = os.environ.get("LLM_BASE_URL")
        if not base or not model:
            raise LLMError("The 'openai' backend needs LLM_BASE_URL and LLM_MODEL (and usually LLM_API_KEY)")
        return OpenAICompatClient(model, base, os.environ.get("LLM_API_KEY", ""))
    raise LLMError(f"Unknown LLM_BACKEND '{backend}' (use 'ollama' or 'openai')")


# First JSON object found in a model reply (tolerates code fences, <think> blocks and chatter).
def parse_json_object(text: str) -> Optional[dict]:
    """First JSON object found in a model reply (tolerates code fences, <think> blocks and chatter)."""
    t = text or ""
    if "</think>" in t:
        t = t.split("</think>", 1)[1]
    dec = json.JSONDecoder()
    i = t.find("{")
    while i != -1:
        try:
            obj, _ = dec.raw_decode(t[i:])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
        i = t.find("{", i + 1)
    return None
