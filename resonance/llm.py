"""Thin, defensive wrapper around Groq chat completions.

Handles the failure modes the hackathon brief warns about:
  * rate limits / transient API errors  -> exponential backoff retries
  * a model failing or returning junk    -> automatic fallback model
  * models wrapping JSON in prose, code fences or <think> blocks -> robust JSON extraction
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Protocol

from .config import settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class ChatModel(Protocol):
    def complete(self, system: str, user: str, *, json_mode: bool = False, temperature: float = 0.7,
                 max_tokens: int = 1200) -> str: ...

    def complete_json(self, system: str, user: str, *, temperature: float = 0.4,
                      max_tokens: int = 1500) -> dict[str, Any]: ...


_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """Pull the first JSON object out of an LLM response."""
    if not text:
        raise ValueError("empty response")
    text = _THINK_RE.sub("", text).strip()
    m = _FENCE_RE.search(text)
    if m:
        text = m.group(1).strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    # find the outermost {...}
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    raise ValueError("no JSON object found in response")


class GroqChat:
    """Groq client with retries and model fallback."""

    def __init__(self, api_key: str | None = None, primary: str | None = None,
                 fallback: str | None = None, max_retries: int = 3):
        api_key = api_key or settings.groq_api_key
        if not api_key:
            raise LLMError("GROQ_API_KEY is not set. Add it to your .env file.")
        from groq import Groq  # imported lazily so tests run without the package configured

        self.client = Groq(api_key=api_key, max_retries=0, timeout=60.0)  # we retry ourselves
        fallbacks = [m.strip() for m in (fallback or settings.fallback_model).split(",") if m.strip()]
        self.models = [primary or settings.primary_model] + [m for m in fallbacks if m != (primary or settings.primary_model)]
        self.max_retries = max_retries
        self.last_model_used: str | None = None

    def _call(self, model: str, system: str, user: str, json_mode: bool, temperature: float,
              max_tokens: int) -> str:
        if "gpt-oss" in model:
            # reasoning tokens count against max_tokens; keep reasoning short and leave room for the answer
            max_tokens = max(max_tokens, 2048)
        kwargs: dict[str, Any] = dict(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if "gpt-oss" in model:
            kwargs["reasoning_effort"] = "low"
        resp = self.client.chat.completions.create(**kwargs)
        return (resp.choices[0].message.content or "").strip()

    def complete(self, system: str, user: str, *, json_mode: bool = False, temperature: float = 0.7,
                 max_tokens: int = 1200) -> str:
        errors = []
        for model in self.models:
            for attempt in range(self.max_retries + 2):
                try:
                    out = self._call(model, system, user, json_mode, temperature, max_tokens)
                    out = _THINK_RE.sub("", out).strip()
                    if out:
                        self.last_model_used = model
                        return out
                    raise LLMError("empty completion")
                except Exception as e:  # noqa: BLE001 - we want to retry on anything
                    errors.append(f"{model} attempt {attempt + 1}: {e}")
                    log.warning("LLM call failed (%s attempt %d): %s", model, attempt + 1, e)
                    msg = str(e).lower()
                    # JSON-mode validation errors won't fix themselves with the same model
                    if ("json_validate_failed" in msg or "tool_use_failed" in msg
                            or "model_not_found" in msg or "does not exist" in msg or "decommissioned" in msg):
                        break
                    # bad key / no access: retrying or switching model won't help
                    if "invalid api key" in msg or "401" in msg or "403" in msg:
                        raise LLMError(f"Groq rejected the request ({e}). Check GROQ_API_KEY.") from e
                    wait = min(8, 1.5 * 2 ** attempt)
                    if "rate_limit" in msg or "429" in msg:
                        m = re.search(r"try again in ([\d.]+)\s*(ms|s)", msg)
                        if m:
                            secs = float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
                            wait = min(45, secs + 1.0)
                        else:
                            wait = 20
                    time.sleep(wait)
        raise LLMError("All LLM attempts failed:\n" + "\n".join(errors[-4:]))

    def complete_json(self, system: str, user: str, *, temperature: float = 0.4,
                      max_tokens: int = 1500) -> dict[str, Any]:
        sys_json = system + "\n\nRespond with ONE valid JSON object only. No prose, no markdown."
        last_err: Exception | None = None
        for json_mode in (True, False):  # some models reject json_mode; retry without it
            try:
                raw = self.complete(sys_json, user, json_mode=json_mode, temperature=temperature,
                                    max_tokens=max_tokens)
                return extract_json(raw)
            except (ValueError, LLMError) as e:
                last_err = e
        raise LLMError(f"Could not get valid JSON from the model: {last_err}")
