"""Sarvam Mayura translation for borrower summaries with numeric validation."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from sarvamai.environment import SarvamAIEnvironment

_CACHE: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
_LOCK = threading.RLock()
_CLIENT: SarvamAI | None = None
_CLIENT_CONFIG: tuple[str, str] | None = None
_NUMBER_VALUE = r"(?:\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_NUMBERS = re.compile(rf"\u20b9\s*{_NUMBER_VALUE}|\b{_NUMBER_VALUE}%?", re.I)
_LANGS = {"hi": "hi-IN", "kn": "kn-IN"}


class TranslationError(ValueError):
    """Safe error text suitable for returning to the frontend."""


def _load_project_environment() -> None:
    project_root = Path(__file__).resolve().parents[2]
    # Load on demand so a long-running dev server can see newly-created local
    # .env files; existing process environment variables retain precedence.
    load_dotenv(project_root / ".env", override=False)
    load_dotenv(project_root / "backend" / ".env", override=False)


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
            result = client.text.translate(
                input=value,
                source_language_code="en-IN",
                target_language_code=target,
                model=model,
                mode=mode,
                numerals_format="international",
            )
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

            pieces: list[str] = []
            cursor = 0
            for match in _NUMBERS.finditer(text):
                if match.start() > cursor:
                    pieces.append(translate_piece(text[cursor:match.start()]))
                pieces.append(match.group())
                cursor = match.end()
            if cursor < len(text):
                pieces.append(translate_piece(text[cursor:]))
            translated = "".join(pieces).strip()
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
        elif target == "kn-IN":
            translated = re.sub(r"\bEMI\b", "ಮಾಸಿಕ ಕಂತು", translated, flags=re.I)
            translated = re.sub(r"\bGST\b", "ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ", translated, flags=re.I)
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


def _translate_text(text: str, target: str) -> str:
    """Mayura v1 has a 1,000-character limit; split long source excerpts safely."""
    remaining = text.strip()
    pieces: list[str] = []
    while len(remaining) > 1000:
        split_at = remaining.rfind(" ", 0, 1000)
        if split_at < 1:
            split_at = 1000
        pieces.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        pieces.append(remaining)
    return " ".join(_translate_request(piece, target) for piece in pieces)


def _numbers(text: str) -> list[str]:
    return [re.sub(r"\s+", "", match.group()).replace(",", "") for match in _NUMBERS.finditer(text)]


def _translate_many(values: list[str], target: str) -> list[str]:
    if not values:
        return []
    workers = max(1, min(8, int(os.environ.get("FINCLAUSE_TRANSLATION_WORKERS", "6")), len(values)))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="finclause-translation") as pool:
        return list(pool.map(lambda value: _translate_text(value, target), values))


def translate_sections(document_id: str, language: str, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if language not in _LANGS:
        raise TranslationError("Unsupported translation language.")
    digest = hashlib.sha256(json.dumps(sections, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    cache_key = (document_id, language, digest)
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
            if item.get("evidence"):
                translated["evidence"] = [next(translated_values) for _ in item["evidence"]]
            translated_items.append(translated)
        out["items"] = translated_items
        translated_sections.append(out)

    with _LOCK:
        _CACHE[cache_key] = translated_sections
    return translated_sections
