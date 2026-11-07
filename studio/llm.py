"""Text adapter: OpenCode Go / Zen, OpenAI-compatible and Anthropic-compatible.

OpenCode Go routes requests per session, so every call carries an
`x-opencode-session` header. Both API shapes are supported:

  STUDIO_LLM_PROTOCOL=openai     POST {base}/chat/completions
  STUDIO_LLM_PROTOCOL=anthropic  POST {base}/messages
  STUDIO_LLM_PROTOCOL=auto       openai, with an anthropic retry on failure
"""
from __future__ import annotations

import json
import os
import random
import re
import time
from typing import Any

import httpx


class LLMError(RuntimeError):
    pass


def config() -> dict[str, str]:
    try:
        from .config import settings

        fallback_model = settings().get("backends", {}).get("llm_model", "")
    except Exception:  # noqa: BLE001
        fallback_model = ""
    return {
        "base_url": (os.getenv("STUDIO_LLM_BASE_URL") or "").rstrip("/"),
        "api_key": os.getenv("STUDIO_LLM_API_KEY", ""),
        "model": os.getenv("STUDIO_LLM_MODEL") or fallback_model,
        "fast": os.getenv("STUDIO_LLM_MODEL_FAST") or os.getenv("STUDIO_LLM_MODEL") or fallback_model,
        "protocol": (os.getenv("STUDIO_LLM_PROTOCOL") or "auto").lower(),
        "session": os.getenv("STUDIO_LLM_SESSION") or "studio-local-01",
    }


def available() -> bool:
    cfg = config()
    return bool(cfg["base_url"] and cfg["api_key"] and cfg["model"])


def _headers(cfg: dict[str, str], protocol: str) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "x-opencode-session": cfg["session"],
    }
    if protocol == "anthropic":
        headers["x-api-key"] = cfg["api_key"]
        headers["anthropic-version"] = "2023-06-01"
    else:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    return headers


def _retry_delay(exc: Exception, attempt: int) -> float:
    """Capacity refusals need a long pause; ordinary failures can retry faster."""
    text = str(exc).lower()
    if "prefill_cap_refused" in text or "cell is at capacity" in text:
        base = 30.0
    elif "429" in text or "rate limit" in text or "too many requests" in text:
        base = 15.0
    elif "503" in text or "unavailable" in text or "overloaded" in text:
        base = 10.0
    else:
        base = 2.0
    match = re.search(r"after\s+(\d+)\s*s", text)
    if match:
        base = max(base, float(match.group(1)))
    delay = min(300.0, base * (2 ** attempt))
    return delay + random.uniform(0, min(5.0, delay * 0.2))


def _post(cfg: dict[str, str], protocol: str, payload: dict[str, Any],
          timeout: float) -> dict[str, Any]:
    url = f"{cfg['base_url']}/messages" if protocol == "anthropic" else f"{cfg['base_url']}/chat/completions"
    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, headers=_headers(cfg, protocol), json=payload)
    if response.status_code >= 400:
        raise LLMError(f"LLM HTTP {response.status_code}: {response.text[:600]}")
    return response.json()


def _text_from(data: dict[str, Any], protocol: str) -> str:
    if protocol == "anthropic":
        blocks = data.get("content") or []
        return "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
    return data["choices"][0]["message"]["content"] or ""


def _extract_json(text: str) -> Any:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
        if not starts:
            raise
        obj, _ = json.JSONDecoder().raw_decode(text[min(starts):])
        return obj


def chat(messages: list[dict[str, str]], *, model: str | None = None, temperature: float = 0.7,
         max_tokens: int = 4096, json_mode: bool = False, timeout: float = 180) -> str:
    cfg = config()
    if not available() and not (cfg["base_url"] and cfg["api_key"]):
        raise LLMError("no LLM configured (set STUDIO_LLM_BASE_URL / API_KEY / MODEL)")
    protocol = cfg["protocol"]
    if protocol not in ("openai", "anthropic"):
        protocol = "openai"

    max_tokens = max(16, int(max_tokens))
    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    turns = [m for m in messages if m["role"] != "system"]

    last: Exception | None = None
    protocols = [protocol] if cfg["protocol"] != "auto" else ["openai", "anthropic"]
    for attempt in range(3):
        for proto in protocols:
            try:
                if proto == "anthropic":
                    payload: dict[str, Any] = {
                        "model": model or cfg["model"],
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "messages": turns,
                    }
                    if system:
                        payload["system"] = system
                else:
                    payload = {
                        "model": model or cfg["model"],
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    }
                    if json_mode:
                        payload["response_format"] = {"type": "json_object"}
                data = _post(cfg, proto, payload, timeout)
                return _text_from(data, proto)
            except Exception as exc:  # noqa: BLE001
                last = exc
                text = str(exc).lower()
                if "gousagelimiterror" in text or "usage limit exceeded" in text:
                    raise
        time.sleep(_retry_delay(last or LLMError("unknown"), attempt))
        temperature = max(0.2, temperature - 0.15)
    raise LLMError(str(last))


def json_chat(system: str, user: str, *, model: str | None = None,
              temperature: float = 0.7, max_tokens: int = 4096) -> Any:
    text = chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        json_mode=True,
    )
    return _extract_json(text)


def list_models() -> list[dict[str, Any]]:
    cfg = config()
    if not cfg["base_url"]:
        return []
    with httpx.Client(timeout=30) as client:
        response = client.get(f"{cfg['base_url']}/models", headers=_headers(cfg, "openai"))
    response.raise_for_status()
    return response.json().get("data", [])
