"""
Thin LLM client — calls OpenAI, Anthropic, or Google Gemini directly.

No CrewAI dependency.  Supports structured JSON output, automatic
retries, and model fallback across three providers.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import anthropic
import openai
from google import genai
from google.genai import types as genai_types

from app.config import settings

logger = logging.getLogger(__name__)

# ── Model catalogue ───────────────────────────────────────────────────

OPENAI_MODELS = {
    "gpt-5.2-2025-12-11", "gpt-5-2025-08-07",
    "gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano",
    "gpt-4o", "gpt-4o-mini",
}
ANTHROPIC_MODELS = {
    "claude-sonnet-4-5-20250929", "claude-sonnet-4-20250514",
    "claude-3-5-sonnet-20241022",
}
GEMINI_MODELS = {
    "gemini-3-flash-preview", "gemini-2.5-flash-preview-05-20",
    "gemini-2.5-pro-preview-05-06",
}

DEFAULT_MODEL = "gpt-5.2-2025-12-11"           # OpenAI — best quality
FALLBACK_MODEL = "claude-sonnet-4-5-20250929"  # Anthropic — cross-provider fallback
TERTIARY_MODEL = "gemini-3-flash-preview"      # Google — fast + cheap third option


def _strip_prefix(model: str) -> str:
    """Remove provider prefix like 'openai/' or 'anthropic/'."""
    return model.split("/", 1)[-1] if "/" in model else model


def _pick_models(primary: str | None = None) -> list[str]:
    """Return ordered model list: primary → fallback → tertiary."""
    mdl = _strip_prefix(primary) if primary else DEFAULT_MODEL
    out: list[str] = [mdl]
    if settings.anthropic_api_key and FALLBACK_MODEL not in out:
        out.append(FALLBACK_MODEL)
    if settings.openai_api_key and DEFAULT_MODEL not in out:
        out.append(DEFAULT_MODEL)
    if settings.google_api_key and TERTIARY_MODEL not in out:
        out.append(TERTIARY_MODEL)
    return out


def _is_openai(model: str) -> bool:
    return model.startswith(("gpt-", "o1", "o3", "o4")) or model in OPENAI_MODELS


def _is_anthropic(model: str) -> bool:
    return model.startswith("claude") or model in ANTHROPIC_MODELS


def _is_gemini(model: str) -> bool:
    return model.startswith("gemini") or model in GEMINI_MODELS


# ── Public API ────────────────────────────────────────────────────────

def complete(
    *,
    system: str,
    user: str,
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    json_mode: bool = False,
    timeout: int = 120,
) -> str:
    """
    Call an LLM and return the assistant text.

    Tries the requested model, then falls back through alternatives.
    """
    ordered = _dedupe(_pick_models(model))
    last_err: Exception | None = None
    errors: list[str] = []
    for mdl in ordered:
        t_call = time.perf_counter()
        try:
            result = _call(
                model=mdl, system=system, user=user,
                temperature=temperature, max_tokens=max_tokens,
                json_mode=json_mode, timeout=timeout,
            )
            elapsed = time.perf_counter() - t_call
            logger.info("LLM call OK [%s] in %.1fs (prompt ~%d chars)", mdl, elapsed, len(user))
            return result
        except Exception as exc:
            elapsed = time.perf_counter() - t_call
            last_err = exc
            err_msg = f"{mdl} failed after {elapsed:.1f}s: {type(exc).__name__}: {exc}"
            errors.append(err_msg)
            logger.warning("LLM call failed — %s", err_msg)
            time.sleep(0.5)
    all_errors = "; ".join(errors)
    logger.error("All LLM models exhausted. Errors: %s", all_errors)
    raise RuntimeError(f"All LLM models failed. Tried: {', '.join(ordered)}. Last error: {last_err}")


def complete_json(
    *,
    system: str,
    user: str,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
    timeout: int = 120,
) -> dict[str, Any]:
    """Call LLM requesting JSON and parse the result."""
    raw = complete(
        system=system, user=user, model=model,
        temperature=temperature, max_tokens=max_tokens,
        json_mode=True, timeout=timeout,
    )
    return extract_json(raw)


# ── Internal dispatchers ──────────────────────────────────────────────

def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _call(
    *, model: str, system: str, user: str,
    temperature: float, max_tokens: int,
    json_mode: bool, timeout: int,
) -> str:
    if _is_openai(model):
        return _call_openai(
            model=model, system=system, user=user,
            temperature=temperature, max_tokens=max_tokens,
            json_mode=json_mode, timeout=timeout,
        )
    if _is_anthropic(model):
        return _call_anthropic(
            model=model, system=system, user=user,
            temperature=temperature, max_tokens=max_tokens,
            timeout=timeout,
        )
    if _is_gemini(model):
        return _call_gemini(
            model=model, system=system, user=user,
            temperature=temperature, max_tokens=max_tokens,
            json_mode=json_mode, timeout=timeout,
        )
    raise ValueError(f"Unknown model provider for '{model}'")


# Models that require max_completion_tokens instead of max_tokens
_NEW_OPENAI_MODELS = {"gpt-5.2-2025-12-11", "gpt-5-2025-08-07", "gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano"}


def _call_openai(
    *, model: str, system: str, user: str,
    temperature: float, max_tokens: int,
    json_mode: bool, timeout: int,
) -> str:
    client = openai.OpenAI(api_key=settings.openai_api_key, timeout=timeout)
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
    }
    # GPT-5 and GPT-4.1 family require max_completion_tokens
    if model in _NEW_OPENAI_MODELS:
        kwargs["max_completion_tokens"] = max_tokens
    else:
        kwargs["max_tokens"] = max_tokens
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    resp = client.chat.completions.create(**kwargs)
    return (resp.choices[0].message.content or "").strip()


def _call_anthropic(
    *, model: str, system: str, user: str,
    temperature: float, max_tokens: int, timeout: int,
) -> str:
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        timeout=max(timeout, 120),   # never less than 120s for long prompts
        max_retries=1,
    )
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in resp.content if hasattr(b, "text")).strip()


def _call_gemini(
    *, model: str, system: str, user: str,
    temperature: float, max_tokens: int,
    json_mode: bool, timeout: int,
) -> str:
    client = genai.Client(api_key=settings.google_api_key)
    config = genai_types.GenerateContentConfig(
        system_instruction=system,
        temperature=temperature,
        max_output_tokens=max_tokens,
    )
    if json_mode:
        config.response_mime_type = "application/json"
    resp = client.models.generate_content(
        model=model,
        contents=user,
        config=config,
    )
    return (resp.text or "").strip()


# ── JSON extraction ───────────────────────────────────────────────────

def extract_json(text: str) -> dict[str, Any]:
    """Robustly extract a JSON dict from LLM text."""
    if not text:
        return {}
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        pass
    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except (json.JSONDecodeError, ValueError):
            pass
    start = text.find("{")
    if start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except (json.JSONDecodeError, ValueError):
                        break
    return {"raw": text}
