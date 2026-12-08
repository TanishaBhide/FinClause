"""Sarvam Mayura translation for borrower summaries with numeric validation."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values, load_dotenv
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from sarvamai.environment import SarvamAIEnvironment

from . import groq_translation

_CACHE: dict[tuple[str, str, str, bool], list[dict[str, Any]]] = {}
_LOCK = threading.RLock()
_CLIENT: SarvamAI | None = None
_CLIENT_CONFIG: tuple[str, str] | None = None
_NUMBER_VALUE = r"(?:\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_NUMBERS = re.compile(rf"\u20b9\s*{_NUMBER_VALUE}|\b{_NUMBER_VALUE}%?", re.I)
_LANGS = {"hi": "hi-IN", "kn": "kn-IN"}
_MAX_CHARS = 1000  # Mayura v1 input limit
_SENTENCE_END = re.compile(r"[.;?!]\s+(?=[A-Z(\"'₹])")
_RETRIES = 2
_RETRY_BACKOFF_SECONDS = (0.4, 1.2)
#: Bump when the post-processing rules in _translate_request change, so stale cached output is not reused.
_CACHE_VERSION = "2"
_INFLIGHT: dict[tuple[tuple[str, str, str], str], Future] = {}
_POOLS: dict[str, ThreadPoolExecutor] = {}


def _worker_count() -> int:
    try:
        return max(1, min(16, int(os.environ.get("FINCLAUSE_TRANSLATION_WORKERS", "8"))))
    except ValueError:
        return 8


def _executor(name: str) -> ThreadPoolExecutor:
    with _LOCK:
        if name not in _POOLS:
            _POOLS[name] = ThreadPoolExecutor(max_workers=_worker_count(), thread_name_prefix=f"finclause-{name}")
        return _POOLS[name]


def _pool() -> ThreadPoolExecutor:
    """Shared pool for translation requests (one per process, not one per HTTP request)."""
    return _executor("translation")


def _fallback_pool() -> ThreadPoolExecutor:
    """Separate pool for fallback pieces, so a request waiting on its pieces can never starve the main pool."""
    return _executor("translation-fallback")


class _TranslationCache:
    """String-level translation cache: in memory (LRU) and in append-only JSONL files on disk.

    Keyed by (target language, model, mode) and the SHA-256 of the English text, so the same
    sentence is never sent to Sarvam twice, across documents and across server restarts.
    Location: ``FINCLAUSE_TRANSLATION_CACHE`` (a directory, or ``off``), otherwise
    ``<FINCLAUSE_DATA_DIR or .finclause-data>/translation_cache``.
    """

    def __init__(self, max_entries: int = 20000) -> None:
        self._memory: OrderedDict[tuple[tuple[str, str, str], str], str] = OrderedDict()
        self._loaded: set[tuple[str, str, str]] = set()
        self._max = max_entries
        self._lock = threading.RLock()

    @staticmethod
    def _directory() -> Path | None:
        setting = os.environ.get("FINCLAUSE_TRANSLATION_CACHE", "").strip()
        if setting.lower() in {"off", "0", "false", "none"}:
            return None
        if setting:
            return Path(setting)
        base = Path(os.environ.get("FINCLAUSE_DATA_DIR", ".finclause-data"))
        if not base.is_absolute():
            base = Path(__file__).resolve().parents[2] / base
        return base / "translation_cache"

    def _file(self, namespace: tuple[str, str, str]) -> Path | None:
        directory = self._directory()
        if directory is None:
            return None
        target, model, mode = namespace
        return directory / f"{target}-{re.sub(r'[^A-Za-z0-9.-]', '_', model)}-{mode}-v{_CACHE_VERSION}.jsonl"

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def _load(self, namespace: tuple[str, str, str]) -> None:
        if namespace in self._loaded:
            return
        self._loaded.add(namespace)
        path = self._file(namespace)
        if path is None or not path.exists():
            return
        try:
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    try:
                        row = json.loads(line)
                        self._memory[(namespace, row["k"])] = row["v"]
                    except (ValueError, KeyError, TypeError):
                        continue  # a partially written line is ignored, never fatal
        except OSError:
            return

    def get(self, namespace: tuple[str, str, str], text: str) -> str | None:
        with self._lock:
            self._load(namespace)
            key = (namespace, self._key(text))
            value = self._memory.get(key)
            if value is not None:
                self._memory.move_to_end(key)
            return value

    def put(self, namespace: tuple[str, str, str], text: str, translated: str) -> None:
        with self._lock:
            self._load(namespace)
            digest = self._key(text)
            self._memory[(namespace, digest)] = translated
            self._memory.move_to_end((namespace, digest))
            while len(self._memory) > self._max:
                self._memory.popitem(last=False)
            path = self._file(namespace)
            if path is None:
                return
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"k": digest, "v": translated}, ensure_ascii=False) + "\n")
            except OSError:
                pass  # caching is an optimisation; never fail a translation because of it

    def clear_memory(self) -> None:
        with self._lock:
            self._memory.clear()
            self._loaded.clear()


_TRANSLATION_CACHE = _TranslationCache()


def clear_memory_cache() -> None:
    """Drop in-memory caches (the on-disk cache is kept). Useful for tests and benchmarks."""
    with _LOCK:
        _CACHE.clear()
    _TRANSLATION_CACHE.clear_memory()


class TranslationError(ValueError):
    """Safe error text suitable for returning to the frontend."""


def _load_project_environment() -> None:
    project_root = Path(__file__).resolve().parents[2]
    # Load on demand so a long-running dev server can see newly-created local
    # .env files; existing process environment variables retain precedence.
    load_dotenv(project_root / ".env", override=False)
    load_dotenv(project_root / "backend" / ".env", override=False)
    # A variable that was empty when the server started (e.g. "GROQ_API_KEY=" before the key was
    # pasted in) must not block the value added to .env later: fill empty values from the files.
    for env_file in (project_root / ".env", project_root / "backend" / ".env"):
        for name, value in dotenv_values(env_file).items():
            if value and not os.environ.get(name, "").strip():
                os.environ[name] = value


def _client() -> tuple[SarvamAI, str, str]:
    global _CLIENT, _CLIENT_CONFIG
    _load_project_environment()
    endpoint = os.environ.get("FINCLAUSE_TRANSLATION_URL", "").strip().rstrip("/")
    if not endpoint:
        raise TranslationError("Translation service is not configured. Set FINCLAUSE_TRANSLATION_URL.")
    if endpoint.endswith("/translate"):
        endpoint = endpoint[:-len("/translate")]
    key = os.environ.get("FINCLAUSE_TRANSLATION_API_KEY", "").strip() or os.environ.get("SARVAM_API_KEY", "").strip()
    if not key:
        raise TranslationError("Sarvam API key is not configured on the backend.")
    model = os.environ.get("FINCLAUSE_TRANSLATION_MODEL", "mayura:v1").strip()
    # The colloquial modes intentionally mix English words into Indian
    # language output. Formal mode is Mayura's pure-language mode and better
    # fits borrower-facing translations requested by the user.
    mode = os.environ.get("FINCLAUSE_TRANSLATION_MODE", "formal").strip()
    if model != "mayura:v1" or mode != "formal":
        raise TranslationError("Configure FINCLAUSE_TRANSLATION_MODEL=mayura:v1 and FINCLAUSE_TRANSLATION_MODE=formal.")

    config = (key, endpoint)
    with _LOCK:
        if _CLIENT is None or _CLIENT_CONFIG != config:
            production = SarvamAIEnvironment.PRODUCTION
            environment = production if endpoint == production.base else SarvamAIEnvironment(
                base=endpoint, creative=production.creative, production=production.production,
            )
            _CLIENT = SarvamAI(api_subscription_key=key, environment=environment, timeout=35.0)
            _CLIENT_CONFIG = config
        return _CLIENT, model, mode


def _clean_output(translated: str, target: str) -> str:
    """Language-specific clean-up shared by all providers (currency words, EMI/GST wording...)."""
    # When an amount is marked, Mayura may add the currency word as well;
    # the original ₹ token already expresses it and should stand alone.
    translated = re.sub(
        rf"(?P<amount>₹\s*{_NUMBER_VALUE})\s*(?:रुपये|रूपये|रुपए|रूपए|रु\.?|ರೂಪಾಯಿಗಳು|ರೂಪಾಯಿಗಳ|ರೂಪಾಯಿ|ರೂ)",
        r"\g<amount>", translated, flags=re.I,
    )
    translated = re.sub(
        rf"({_NUMBER_VALUE}%)\s*(?:रुपये|रूपये|रुपए|रूपए|रु\.?|ರೂಪಾಯಿಗಳು|ರೂಪಾಯಿಗಳ|ರೂಪಾಯಿ|ರೂ)",
        r"\1", translated, flags=re.I,
    )
    # Mayura sometimes repeats the unit after retaining a percentage sign.
    translated = re.sub(rf"({_NUMBER_VALUE}%)\s*(?:प्रतिशत|ಶೇಕಡಾ|ಶೇಕಡ)", r"\1", translated)
    if target == "hi-IN":
        translated = re.sub(r"\bई?एमआई\b|\bEMI\b", "मासिक किस्त", translated, flags=re.I)
        translated = re.sub(r"जी\.?एस\.?टी\.?|\bGST\b", "वस्तु एवं सेवा कर", translated, flags=re.I)
        # "monthly EMI" -> "मासिक EMI" -> "मासिक मासिक किस्त": drop the doubled word
        translated = re.sub(r"(?:मासिक\s+)+मासिक किस्त", "मासिक किस्त", translated)
    elif target == "kn-IN":
        translated = re.sub(r"\bEMI\b", "ಮಾಸಿಕ ಕಂತು", translated, flags=re.I)
        translated = re.sub(r"\bGST\b", "ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ", translated, flags=re.I)
        translated = re.sub(r"(?:(?:ಮಾಸಿಕ|ತಿಂಗಳ)\s+)+ಮಾಸಿಕ ಕಂತು", "ಮಾಸಿಕ ಕಂತು", translated)
        translated = re.sub(rf"(₹\s*{_NUMBER_VALUE})(?=[\u0c80-\u0cff])", r"\1 ", translated)
        translated = re.sub(rf"({_NUMBER_VALUE}%)\s*(?:ಒಂದು\s+)?ವರ್ಷವಾಗಿದೆ", r"\1 ಪ್ರತಿ ವರ್ಷ ಇದೆ", translated)
        translated = re.sub(
            rf"ದಂಡವು\s*(₹\s*{_NUMBER_VALUE})\s*ಜೊತೆಗೆ ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ ಜೊತೆಗೆ ಪ್ರತಿ ವಿಫಲ ಪ್ರಯತ್ನಕ್ಕೆ ಅನ್ವಯವಾಗುತ್ತದೆ",
            r"ಪ್ರತಿ ವಿಫಲ ಪ್ರಯತ್ನಕ್ಕೆ \1 ದಂಡ ಮತ್ತು ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ ಪಾವತಿಸಬೇಕು", translated,
        )
        translated = re.sub(
            rf"ಬಡ್ಡಿ(?:\s+ದರ(?:ವು)?)?\s+({_NUMBER_VALUE}%)\s+(\d+\s+ತಿಂಗಳುಗಳಿಗೆ)\s+ವರ್ಷಕ್ಕೆ(?:\.\s*ಇರುತ್ತದೆ)?\.?",
            r"ವಾರ್ಷಿಕ ಬಡ್ಡಿದರ \1 ಆಗಿದೆ; ಅವಧಿ \2.", translated,
        )
    return translated


def _translate_request(text: str, target: str) -> str:
    client, model, mode = _client()
    # Keep amounts, dates, and numeric values/percentages exact while leaving
    # duration units available for translation (e.g. "36 months" → "36 महीने").
    protected: list[str] = []

    def protect(match: re.Match[str]) -> str:
        protected.append(match.group())
        return f"[[{884731 + len(protected) - 1}]]"

    request_text = _NUMBERS.sub(protect, text)
    try:
        def request(value: str) -> str:
            # Transient failures (rate limiting, 5xx, timeouts) are retried briefly with
            # backoff instead of failing the whole summary on a single slow call.
            for attempt in range(_RETRIES + 1):
                try:
                    result = client.text.translate(
                        input=value,
                        source_language_code="en-IN",
                        target_language_code=target,
                        model=model,
                        mode=mode,
                        numerals_format="international",
                    )
                    break
                except ApiError as exc:
                    transient = exc.status_code == 429 or (exc.status_code or 0) >= 500
                    if not transient or attempt == _RETRIES:
                        raise
                except (httpx.TimeoutException, httpx.NetworkError, TimeoutError):
                    if attempt == _RETRIES:
                        raise
                time.sleep(_RETRY_BACKOFF_SECONDS[attempt])
            value = getattr(result, "translated_text", None)
            if not isinstance(value, str) or not value.strip():
                raise TranslationError("Sarvam returned an empty translation.")
            return value.strip()

        translated = request(request_text)
        missing_marker = False
        for index, original in enumerate(protected):
            marker = 884731 + index
            marker_pattern = re.compile(rf"(?:\[\s*\])*\[*\s*{marker}\s*\]*")
            if marker_pattern.search(translated):
                translated = marker_pattern.sub(lambda _match: original, translated)
            else:
                missing_marker = True

        if missing_marker:
            # Mayura can occasionally drop a placeholder. Translate the text
            # around values in separate pieces rather than risk losing a value.
            def translate_piece(value: str) -> str:
                if not value.strip():
                    return value
                left = value[: len(value) - len(value.lstrip())]
                right = value[len(value.rstrip()):]
                return left + request(value.strip()) + right

            # Split into [text, value, text, value, ...]; values stay verbatim, the text
            # pieces are translated in parallel (previously one after another).
            segments: list[tuple[bool, str]] = []
            cursor = 0
            for match in _NUMBERS.finditer(text):
                if match.start() > cursor:
                    segments.append((True, text[cursor:match.start()]))
                segments.append((False, match.group()))
                cursor = match.end()
            if cursor < len(text):
                segments.append((True, text[cursor:]))
            futures = [_fallback_pool().submit(translate_piece, value) if is_text else None for is_text, value in segments]
            translated = "".join(
                future.result() if future is not None else value
                for future, (_, value) in zip(futures, segments)
            ).strip()
        return _clean_output(translated, target)
    except ApiError as exc:
        status = exc.status_code
        if status == 403:
            message = "Sarvam rejected the API key. Check backend credentials."
        elif status == 402:
            message = "Sarvam translation credits are exhausted. Add credits and try again."
        elif status == 429:
            message = "Sarvam is rate limiting translation requests. Please retry shortly."
        elif status in {400, 422}:
            message = "Sarvam could not process a translation request. Check its text and language settings."
        elif status is not None and status >= 500:
            message = "Sarvam translation is temporarily unavailable. Please retry shortly."
        else:
            message = "Sarvam translation request failed."
        # Never include SDK exceptions, headers, response bodies, or credentials in logs or responses.
        raise TranslationError(message) from None
    except (httpx.TimeoutException, httpx.NetworkError, TimeoutError):
        raise TranslationError("Could not connect to Sarvam. Check the backend network and retry.") from None
    except TranslationError:
        raise
    except Exception:
        raise TranslationError("Sarvam translation request failed unexpectedly.") from None


def _provider() -> str:
    """'groq' or 'sarvam'. FINCLAUSE_TRANSLATION_PROVIDER overrides; by default Groq is used when
    GROQ_API_KEY is set, otherwise Sarvam."""
    _load_project_environment()
    choice = os.environ.get("FINCLAUSE_TRANSLATION_PROVIDER", "auto").strip().lower()
    if choice in {"groq", "sarvam"}:
        return choice
    if groq_translation.is_configured():
        return "groq"
    if os.environ.get("FINCLAUSE_TRANSLATION_URL", "").strip() and (
            os.environ.get("FINCLAUSE_TRANSLATION_API_KEY", "").strip() or os.environ.get("SARVAM_API_KEY", "").strip()):
        return "sarvam"
    raise TranslationError("Translation is not configured. Add GROQ_API_KEY to the project .env file "
                           "(or configure Sarvam), then restart the backend.")


def provider_status() -> dict[str, Any]:
    """For the health endpoint: which provider is configured (never reveals keys)."""
    try:
        provider = _provider()
    except TranslationError as exc:
        return {"available": False, "provider": None, "message": str(exc)}
    model = None
    if provider == "groq":
        try:
            model = groq_translation.model_name()
        except groq_translation.GroqError as exc:
            return {"available": False, "provider": "groq", "message": str(exc)}
    return {"available": True, "provider": provider, "model": model}


def _namespace(target: str) -> tuple[str, str, str]:
    """Cache namespace: translations from different providers/models are kept apart."""
    if _provider() == "groq":
        try:
            return (target, groq_translation.model_name(), "groq")
        except groq_translation.GroqError as exc:
            raise TranslationError(str(exc)) from None
    _, model, mode = _client()
    return (target, model, mode)


def _protect(text: str) -> tuple[str, list[str]]:
    values: list[str] = []

    def protect(match: re.Match[str]) -> str:
        values.append(match.group())
        return f"[[{884731 + len(values) - 1}]]"

    return _NUMBERS.sub(protect, text), values


def _restore(translated: str, values: list[str]) -> str | None:
    for index, original in enumerate(values):
        pattern = re.compile(rf"(?:\[\s*\])*\[*\s*{884731 + index}\s*\]*")
        if not pattern.search(translated):
            return None
        translated = pattern.sub(lambda _match: original, translated)
    return translated


def _translate_owned_groq(texts: list[str], target: str) -> list[str]:
    """Translate with Groq in batches; numbers are protected and verified, failures fall back safely."""
    try:
        protected = [_protect(text) for text in texts]
        results = groq_translation.translate_protected(
            [p for p, _ in protected], target, _pool(), lambda i, t: _restore(t, protected[i][1]))
        failed = [i for i, value in enumerate(results) if value is None]
        if failed:
            # Translate only the words around each value; the values themselves are never sent.
            plans: list[tuple[int, list[tuple[bool, str]]]] = []
            pieces: list[str] = []
            for i in failed:
                segments: list[tuple[bool, str]] = []
                cursor = 0
                for match in _NUMBERS.finditer(texts[i]):
                    if match.start() > cursor:
                        segments.append((True, texts[i][cursor:match.start()]))
                    segments.append((False, match.group()))
                    cursor = match.end()
                if cursor < len(texts[i]):
                    segments.append((True, texts[i][cursor:]))
                plans.append((i, segments))
                pieces.extend(value.strip() for is_text, value in segments if is_text and value.strip())
            piece_out = groq_translation.translate_protected(pieces, target, _pool(), lambda _i, t: t) if pieces else []
            lookup = iter(piece_out)
            for i, segments in plans:
                parts = []
                for is_text, value in segments:
                    if is_text and value.strip():
                        translated_piece = next(lookup)
                        lead = value[: len(value) - len(value.lstrip())]
                        trail = value[len(value.rstrip()):]
                        parts.append(lead + (translated_piece or value.strip()) + trail)
                    else:
                        parts.append(value)
                results[i] = "".join(parts).strip()
        return [_clean_output(value or text, target) for value, text in zip(results, texts)]
    except groq_translation.GroqError as exc:
        raise TranslationError(str(exc)) from None


def _split_chunks(text: str) -> list[str]:
    """Mayura v1 has a 1,000-character limit: split long text, preferring sentence ends, then spaces."""
    remaining = text.strip()
    pieces: list[str] = []
    while len(remaining) > _MAX_CHARS:
        window = remaining[:_MAX_CHARS]
        ends = [m.end() for m in _SENTENCE_END.finditer(window)]
        split_at = ends[-1] if ends and ends[-1] > _MAX_CHARS // 2 else window.rfind(" ")
        if split_at < 1:
            split_at = _MAX_CHARS
        pieces.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        pieces.append(remaining)
    return pieces


def _translate_text(text: str, target: str) -> str:
    """Translate one text of any length; its ≤1,000-character chunks are translated in parallel."""
    chunks = _split_chunks(text)
    if len(chunks) <= 1:
        return _translate_request(chunks[0], target) if chunks else ""
    return " ".join(future.result() for future in [_pool().submit(_translate_request, c, target) for c in chunks])


def _numbers(text: str) -> list[str]:
    return [re.sub(r"\s+", "", match.group()).replace(",", "") for match in _NUMBERS.finditer(text)]


def _translate_many(values: list[str], target: str) -> list[str]:
    """Translate many strings with as little waiting as possible.

    * each distinct string is translated once (titles and phrases repeat across sections);
    * strings already translated before (any document, any earlier server run) come from the cache;
    * a string another request is already translating is awaited, not requested again;
    * every chunk of every remaining string is sent to the worker pool at once.
    """
    if not values:
        return []
    namespace = _namespace(target)  # validates configuration before any work is queued
    use_groq = namespace[2] == "groq"
    unique = list(dict.fromkeys(value.strip() for value in values))
    results: dict[str, str] = {}
    owned: dict[str, Future] = {}
    awaited: dict[str, Future] = {}
    for text in unique:
        if not text:
            results[text] = ""
            continue
        cached = _TRANSLATION_CACHE.get(namespace, text)
        if cached is not None:
            results[text] = cached
            continue
        with _LOCK:
            pending = _INFLIGHT.get((namespace, text))
            if pending is None:
                pending = Future()
                _INFLIGHT[(namespace, text)] = pending
                owned[text] = pending
            else:
                awaited[text] = pending

    if use_groq and owned:
        # Groq: a few batched requests for all strings (rate-limit friendly); results wrapped as futures
        groq_future: Future = Future()
        try:
            groq_future.set_result(dict(zip(owned, _translate_owned_groq(list(owned), target))))
        except BaseException as exc:  # noqa: BLE001
            groq_future.set_exception(exc)
        chunk_futures = {text: [_pool().submit(lambda t=text: groq_future.result()[t])] for text in owned}
    else:
        chunk_futures = {text: [_pool().submit(_translate_request, chunk, target) for chunk in _split_chunks(text)]
                         for text in owned}
    first_error: BaseException | None = None
    for text, futures in chunk_futures.items():
        try:
            if first_error is not None:
                for future in futures:
                    future.cancel()  # do not spend credits once the summary has already failed
            translated = " ".join(future.result() for future in futures)
            if sorted(_numbers(text)) == sorted(_numbers(translated)):
                _TRANSLATION_CACHE.put(namespace, text, translated)  # only cache validated translations
            results[text] = translated
            owned[text].set_result(translated)
        except BaseException as exc:  # noqa: BLE001 - re-raised below after every waiter is released
            error = exc if isinstance(exc, TranslationError) else TranslationError("Sarvam translation request failed.")
            owned[text].set_exception(error)
            first_error = first_error or error
        finally:
            with _LOCK:
                _INFLIGHT.pop((namespace, text), None)
    for text, future in awaited.items():
        try:
            results[text] = future.result()
        except BaseException as exc:  # noqa: BLE001
            first_error = first_error or exc
    if first_error is not None:
        raise first_error
    return [results[value.strip()] for value in values]


def translate_sections(
    document_id: str, language: str, sections: list[dict[str, Any]], include_evidence: bool = True,
) -> list[dict[str, Any]]:
    """Translate summary sections. With ``include_evidence=False`` the (long, collapsed) source
    statements stay in English, so the visible summary can be shown first and the evidence
    translated in a second request (which then reuses every already-translated string)."""
    if language not in _LANGS:
        raise TranslationError("Unsupported translation language.")
    digest = hashlib.sha256(json.dumps(sections, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    cache_key = (document_id, language, digest, include_evidence)
    with _LOCK:
        if cache_key in _CACHE:
            return _CACHE[cache_key]

    values: list[str] = []
    for section in sections:
        values.append(str(section.get("title", "")))
        if section.get("intro"):
            values.append(str(section["intro"]))
        for item in section.get("items", []):
            values.append(str(item.get("text", "")))
            if include_evidence:
                values.extend(str(value) for value in item.get("evidence", []) or [])
    translated_values = iter(_translate_many(values, _LANGS[language]))

    translated_sections = []
    for section in sections:
        out = dict(section)
        out["title"] = next(translated_values)
        if section.get("intro"):
            out["intro"] = next(translated_values)
        translated_items = []
        for item in section.get("items", []):
            translated = dict(item)
            translated["text"] = next(translated_values)
            source_numbers = _numbers(str(item.get("text", "")))
            translated_numbers = _numbers(translated["text"])
            if sorted(source_numbers) != sorted(translated_numbers):
                translated["review"] = True
                translated["translation_warning"] = "Financial values could not be validated in this translated section. Please review the English version."
            if item.get("evidence") and include_evidence:
                translated["evidence"] = [next(translated_values) for _ in item["evidence"]]
            translated_items.append(translated)
        out["items"] = translated_items
        translated_sections.append(out)

    with _LOCK:
        _CACHE[cache_key] = translated_sections
    return translated_sections
