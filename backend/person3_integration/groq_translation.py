"""Groq (OpenAI-compatible chat API) translation of borrower summaries into Hindi and Kannada.

Strings are sent in batches (one JSON array per request) so a whole summary needs only a few
requests, which keeps within Groq's per-minute rate limits. Financial values are replaced by
numbered placeholders before sending and restored afterwards, so amounts, rates and dates can
never be changed by the model. Any string whose placeholders do not come back intact, or that
comes back in the wrong script, is retried on its own.

Configuration (project ``.env``):
    GROQ_API_KEY            required
    FINCLAUSE_GROQ_MODEL    optional, default ``llama-3.3-70b-versatile``; if Groq no longer offers
                            the configured model, the best available model is chosen automatically
    FINCLAUSE_GROQ_BASE_URL optional, default ``https://api.groq.com/openai/v1``
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

import httpx

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
#: Measured on this project's summaries: ~0.6-1.0 s per batch with low reasoning effort, every
#: placeholder kept, and the most natural Hindi/Kannada of the models offered on the account.
DEFAULT_MODEL = "openai/gpt-oss-120b"
#: Used when the configured model is not available on the account (best first).
PREFERRED_MODELS = (
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "moonshotai/kimi-k2-instruct",
    "qwen/qwen3.8-27b",
    "qwen/qwen3-32b",
    "llama-3.1-8b-instant",
)
LANGUAGE_NAMES = {"hi-IN": "Hindi", "kn-IN": "Kannada"}
_SCRIPT = {"hi-IN": re.compile(r"[ऀ-ॿ]"), "kn-IN": re.compile(r"[ಀ-೿]")}
_PLACEHOLDER = re.compile(r"\[\[(\d+)\]\]")
# Batches run in parallel. Kept moderate: smaller batches finish sooner, but each one repeats the
# instructions, which costs tokens against Groq's tokens-per-minute limit (8,000/min on free tier).
_MAX_BATCH_CHARS = 1500
_MAX_BATCH_ITEMS = 8
_MAX_ATTEMPTS = 4
_MAX_RETRY_WAIT_SECONDS = 20.0
#: Longest a single request may wait for rate limits before giving up with a clear message.
_MAX_TOTAL_WAIT_SECONDS = 45.0
#: Models a request may move to when the primary model is rate limited (best quality first; each has
#: its own per-minute token budget). Only models actually offered to the key are used.
SPILLOVER_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile",
                    "meta-llama/llama-4-maverick-17b-128e-instruct", "qwen/qwen3.8-27b", "qwen/qwen3-32b")

_lock = threading.Lock()
_resolved_model: dict[tuple[str, str], str] = {}
_alternates: dict[tuple[str, str], list[str]] = {}
_cooling_until: dict[tuple[str, str], float] = {}
_no_reasoning_option: set[str] = set()
_usage: dict[str, int] = {}
_http: Optional[httpx.Client] = None


class GroqError(RuntimeError):
    """Safe, user-facing error text (never contains the key or response bodies)."""


def is_configured() -> bool:
    return bool(os.environ.get("GROQ_API_KEY", "").strip())


def _settings() -> tuple[str, str, str]:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise GroqError("Groq translation is not configured. Add GROQ_API_KEY to the project .env file.")
    base = os.environ.get("FINCLAUSE_GROQ_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/") or DEFAULT_BASE_URL
    model = os.environ.get("FINCLAUSE_GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    return key, base, model


def _resolve(key: str, base: str, configured: str) -> str:
    """Check once per process that the configured model exists; otherwise pick the best available."""
    cached = _resolved_model.get((base, configured))
    if cached:
        return cached
    try:
        chosen = _pick_model(key, base, configured)
    except (GroqError, httpx.HTTPError, ValueError):
        return configured  # model list unavailable: try the configured model as-is
    with _lock:
        _resolved_model[(base, configured)] = chosen
    return chosen


def model_name() -> str:
    """The model that will be used (after any automatic fallback)."""
    key, base, model = _settings()
    return _resolve(key, base, model)


def _model_options(model: str) -> dict:
    """Per-model request options: reasoning models must not spend time and tokens 'thinking'."""
    if model in _no_reasoning_option:
        return {}
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low"}
    if model.startswith("qwen/qwen3"):
        return {"reasoning_effort": "none"}
    return {}


def _client() -> httpx.Client:
    global _http
    with _lock:
        if _http is None:
            _http = httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))
        return _http


def _error_for(status: int) -> GroqError:
    if status == 401:
        return GroqError("Groq rejected the API key. Check GROQ_API_KEY in the project .env file.")
    if status == 403:
        return GroqError("Groq refused the request for this API key (permission or region). Check the key in the Groq console.")
    if status == 429:
        return GroqError("Groq is rate limiting translation requests (free-tier limit reached). Please retry in a minute.")
    if status == 413:
        return GroqError("The summary is too large for one Groq request.")
    if status >= 500:
        return GroqError("Groq is temporarily unavailable. Please retry shortly.")
    return GroqError("Groq could not process the translation request.")


def _retry_wait(response: Optional[httpx.Response], attempt: int) -> float:
    if response is not None:
        header = response.headers.get("retry-after")
        try:
            if header is not None:
                return min(_MAX_RETRY_WAIT_SECONDS, max(0.5, float(header)))
        except ValueError:
            pass
    return min(_MAX_RETRY_WAIT_SECONDS, 0.8 * (2 ** attempt))


def _available_models(key: str, base: str) -> list[str]:
    response = _client().get(f"{base}/models", headers={"Authorization": f"Bearer {key}"})
    if response.status_code != 200:
        raise _error_for(response.status_code)
    return [m.get("id", "") for m in response.json().get("data", []) if m.get("active", True)]


def _pick_model(key: str, base: str, configured: str) -> str:
    available = _available_models(key, base)
    for candidate in (configured, *PREFERRED_MODELS):
        if candidate in available:
            return candidate
    usable = [m for m in available if not re.search(r"whisper|guard|tts|orpheus|playai|compound|prompt", m, re.I)]
    if not usable:
        raise GroqError("No suitable Groq chat model is available for this API key.")
    return usable[0]


def _alternate_models(key: str, base: str, primary: str) -> list[str]:
    """Primary model first, then the other good translation models on the account (each Groq model
    has its own tokens-per-minute budget, so spilling over multiplies throughput)."""
    with _lock:
        cached = _alternates.get((base, primary))
    if cached is not None:
        return cached
    try:
        available = set(_available_models(key, base))
    except (GroqError, httpx.HTTPError, ValueError):
        available = set()
    order = [primary] + [m for m in SPILLOVER_MODELS if m != primary and m in available]
    with _lock:
        _alternates[(base, primary)] = order
    return order


_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h)")


def _parse_reset(value: Optional[str]) -> Optional[float]:
    """Groq reset headers look like '7.66s', '1m2.5s' or '250ms'."""
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    seconds = 0.0
    for amount, unit in _DURATION_PART.findall(value):
        seconds += float(amount) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return seconds or None


def _cool_down_seconds(response: httpx.Response) -> float:
    """How long until this model accepts requests again, from Groq's own headers."""
    candidates = [_parse_reset(response.headers.get(h)) for h in
                  ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests")]
    known = [c for c in candidates if c is not None]
    return min(_MAX_RETRY_WAIT_SECONDS, max(0.25, max(known))) if known else 2.0


def _chat(messages: list[dict], *, json_mode: bool) -> str:
    """One real Groq chat request. On a rate limit the request moves to the next model that is not
    cooling down; only if every model is cooling down does it wait (exactly as long as Groq says)."""
    key, base, configured = _settings()
    primary = _resolve(key, base, configured)
    models = _alternate_models(key, base, primary)
    deadline = time.monotonic() + _MAX_TOTAL_WAIT_SECONDS
    response: Optional[httpx.Response] = None
    network_failures = 0
    server_failures = 0
    while True:
        now = time.monotonic()
        with _lock:
            ready = [m for m in models if _cooling_until.get((base, m), 0.0) <= now]
        if not ready:
            wake = min(_cooling_until.get((base, m), now) for m in models)
            if wake > deadline:
                raise _error_for(429)
            time.sleep(max(0.05, wake - now))
            continue
        model = ready[0]
        body = {"model": model, "messages": messages, "temperature": 0, "max_completion_tokens": 8000,
                **_model_options(model)}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            response = _client().post(f"{base}/chat/completions", json=body,
                                      headers={"Authorization": f"Bearer {key}"})
        except (httpx.TimeoutException, httpx.NetworkError):
            network_failures += 1
            if network_failures >= _MAX_ATTEMPTS:
                raise GroqError("Could not connect to Groq. Check the internet connection and retry.") from None
            time.sleep(0.5 * network_failures)
            continue
        if response.status_code == 200:
            try:
                content = response.json()["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError, ValueError):
                raise GroqError("Groq returned an unexpected response.") from None
            if not isinstance(content, str) or not content.strip():
                raise GroqError("Groq returned an empty translation.")
            with _lock:
                _usage[model] = _usage.get(model, 0) + 1
            return content
        text = response.text.lower()
        if response.status_code in (400, 404) and "model" in text and any(
                phrase in text for phrase in ("decommission", "not found", "does not exist", "not exist")):
            # Model retired or not on this account: never use it again in this process.
            with _lock:
                models = [m for m in models if m != model]
                _alternates[(base, primary)] = models
            if not models:
                replacement = _pick_model(key, base, configured)
                with _lock:
                    _resolved_model[(base, configured)] = replacement
                models = [replacement]
            continue
        if response.status_code == 400 and "reasoning" in text and "reasoning_effort" in body:
            with _lock:
                _no_reasoning_option.add(model)
            continue
        if response.status_code == 400 and json_mode and "json" in text:
            raise GroqError("Groq could not produce valid JSON for this batch.")
        if response.status_code == 429 or response.status_code >= 500:
            if response.status_code >= 500:
                server_failures += 1
                if server_failures >= _MAX_ATTEMPTS:
                    raise _error_for(response.status_code)
            with _lock:
                _cooling_until[(base, model)] = time.monotonic() + _cool_down_seconds(response)
            if time.monotonic() > deadline:
                raise _error_for(response.status_code)
            continue
        raise _error_for(response.status_code)


def usage_counts() -> dict[str, int]:
    """Successful Groq requests per model in this process (for diagnostics)."""
    with _lock:
        return dict(_usage)


def _system_prompt(language: str, count: int) -> str:
    return (
        f"You translate short English explanations of a loan or insurance document into {language} for ordinary "
        f"borrowers in India. Use simple, formal, natural {language} in the {language} script; avoid English words "
        "where a common native word exists (but keep acronyms such as EMI or GST only if there is no common word).\n"
        "Rules:\n"
        "1. Placeholders such as [[884731]] stand for amounts, rates or dates. Copy every placeholder exactly as "
        "written, exactly once, and never translate, change, merge or drop them.\n"
        "2. Translate the meaning faithfully. Do not add, remove or explain anything.\n"
        f"3. Reply with only a JSON object of the form {{\"translations\": [...]}} containing exactly {count} "
        "strings, in the same order as the input."
    )


def _translate_batch(texts: list[str], target: str) -> list[Optional[str]]:
    """One request for several strings. Returns None for any string that has to be retried."""
    language = LANGUAGE_NAMES[target]
    messages = [
        {"role": "system", "content": _system_prompt(language, len(texts))},
        {"role": "user", "content": json.dumps({"strings": texts}, ensure_ascii=False)},
    ]
    try:
        content = _chat(messages, json_mode=True)
        parsed = json.loads(content)
        items = parsed.get("translations") if isinstance(parsed, dict) else parsed
    except (GroqError, ValueError) as exc:
        if isinstance(exc, GroqError) and "JSON" not in str(exc):
            raise
        return [None] * len(texts)
    if not isinstance(items, list) or len(items) != len(texts):
        return [None] * len(texts)
    return [item.strip() if isinstance(item, str) and item.strip() else None for item in items]


def _translate_single(text: str, target: str) -> str:
    language = LANGUAGE_NAMES[target]
    messages = [
        {"role": "system", "content": _system_prompt(language, 1)},
        {"role": "user", "content": json.dumps({"strings": [text]}, ensure_ascii=False)},
    ]
    content = _chat(messages, json_mode=True)
    try:
        parsed = json.loads(content)
        value = (parsed.get("translations") or [None])[0] if isinstance(parsed, dict) else None
    except ValueError:
        value = None
    if not isinstance(value, str) or not value.strip():
        raise GroqError("Groq returned an empty translation.")
    return value.strip()


def _acceptable(source: str, translated: Optional[str], target: str) -> bool:
    if not translated:
        return False
    if sorted(_PLACEHOLDER.findall(source)) != sorted(_PLACEHOLDER.findall(translated)):
        return False
    letters = re.sub(r"\[\[\d+\]\]|[\W\d_]", "", source)
    return not letters or bool(_SCRIPT[target].search(translated))


def _batches(texts: list[str]) -> list[list[int]]:
    groups: list[list[int]] = []
    current: list[int] = []
    size = 0
    for index, text in enumerate(texts):
        if current and (size + len(text) > _MAX_BATCH_CHARS or len(current) >= _MAX_BATCH_ITEMS):
            groups.append(current)
            current, size = [], 0
        current.append(index)
        size += len(text)
    if current:
        groups.append(current)
    return groups


def translate_protected(texts: list[str], target: str, pool: ThreadPoolExecutor,
                        restore: Callable[[int, str], Optional[str]]) -> list[Optional[str]]:
    """Translate texts whose numbers are already replaced by ``[[n]]`` placeholders.

    ``restore(index, translated)`` puts the original values back; it returns None if that is not
    possible. Batches run in parallel on ``pool``; failed strings are retried one at a time.
    Returns None for a string that still could not be translated safely (the caller falls back).
    """
    if target not in LANGUAGE_NAMES:
        raise GroqError("Unsupported translation language.")
    results: list[Optional[str]] = [None] * len(texts)
    futures = [(group, pool.submit(_translate_batch, [texts[i] for i in group], target)) for group in _batches(texts)]
    for group, future in futures:
        for index, translated in zip(group, future.result()):
            if _acceptable(texts[index], translated, target):
                results[index] = restore(index, translated)
    retry = [i for i, value in enumerate(results) if value is None]
    retry_futures = {i: pool.submit(_translate_single, texts[i], target) for i in retry}
    for index, future in retry_futures.items():
        try:
            translated = future.result()
        except GroqError as exc:
            if "empty" not in str(exc):
                raise
            continue
        if _acceptable(texts[index], translated, target):
            results[index] = restore(index, translated)
    return results
