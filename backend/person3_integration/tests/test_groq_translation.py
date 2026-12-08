"""Groq translation provider: batching, value protection, retries, errors, model fallback.

Groq is simulated with httpx.MockTransport (no API key or network needed).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from person3_integration import groq_translation, translation


class FakeGroq:
    """Translates by prefixing each string with a Hindi/Kannada word; placeholders are kept."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.models = ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]
        self.drop_placeholder_once = False
        self.status_queue: list[tuple[int, dict]] = []
        self.decommissioned: set[str] = set()

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-groq-key"
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": m, "active": True} for m in self.models]})
        body = json.loads(request.content)
        self.requests.append(body)
        if self.status_queue:
            status, headers = self.status_queue.pop(0)
            return httpx.Response(status, headers=headers, json={"error": {"message": "x"}})
        if body["model"] in self.decommissioned:
            return httpx.Response(400, json={"error": {"message": f"The model `{body['model']}` has been decommissioned"}})
        strings = json.loads(body["messages"][1]["content"])["strings"]
        prefix = "कन्नड़" if "Kannada" in body["messages"][0]["content"] else "हिंदी"
        if "Kannada" in body["messages"][0]["content"]:
            prefix = "ಕನ್ನಡ"
        out = [f"{prefix} {s}" for s in strings]
        if self.drop_placeholder_once and len(strings) > 1:
            self.drop_placeholder_once = False
            first = next(i for i, value in enumerate(out) if "[[" in value)
            out[first] = re.sub(r"\[\[\d+\]\]", "", out[first], count=1)  # one string loses one value
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"translations": out}, ensure_ascii=False)}}]})


@pytest.fixture
def groq(monkeypatch, tmp_path):
    fake = FakeGroq()
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("FINCLAUSE_TRANSLATION_PROVIDER", "auto")
    monkeypatch.setenv("FINCLAUSE_TRANSLATION_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("FINCLAUSE_GROQ_MODEL", raising=False)
    monkeypatch.setattr(groq_translation, "_http", httpx.Client(transport=httpx.MockTransport(fake.handler)))
    monkeypatch.setattr(groq_translation, "_retry_wait", lambda response, attempt: 0.0)
    groq_translation._resolved_model.clear()
    groq_translation._alternates.clear()
    groq_translation._cooling_until.clear()
    translation.clear_memory_cache()
    yield fake
    translation.clear_memory_cache()
    groq_translation._resolved_model.clear()


SECTIONS = [
    {"id": "loan", "title": "Your loan and interest", "items": [
        {"id": "a", "text": "The loan amount is ₹5,00,000.", "sources": []},
        {"id": "b", "text": "The interest rate is 12.50% per annum for 36 months.", "sources": []},
        {"id": "c", "text": "If an auto-debit fails, a penalty of ₹590 plus GST applies.", "sources": [],
         "evidence": ["Clause 3 says 4%.", "Clause 7 says 5%."]},
    ]},
]


def test_auto_selects_groq_when_key_present(groq) -> None:
    assert translation._provider() == "groq"
    status = translation.provider_status()
    assert status == {"available": True, "provider": "groq", "model": "openai/gpt-oss-120b"}


def test_not_configured_message_names_the_file(monkeypatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("FINCLAUSE_TRANSLATION_URL", raising=False)
    monkeypatch.setenv("FINCLAUSE_TRANSLATION_PROVIDER", "auto")
    monkeypatch.setattr(translation, "_load_project_environment", lambda: None)
    status = translation.provider_status()
    assert status["available"] is False and "GROQ_API_KEY" in status["message"] and ".env" in status["message"]


@pytest.mark.parametrize("language,script", [("hi", r"[ऀ-ॿ]"), ("kn", r"[ಀ-೿]")])
def test_sections_translated_in_one_batch_with_values_intact(groq, language, script) -> None:
    result = translation.translate_sections("doc-1", language, SECTIONS)
    items = result[0]["items"]
    assert len(groq.requests) == 1  # title + 3 items + 2 evidence strings in a single request
    assert re.search(script, items[0]["text"])
    assert "₹5,00,000" in items[0]["text"] and "12.50%" in items[1]["text"] and "36" in items[1]["text"]
    assert "₹590" in items[2]["text"]
    assert not any(item.get("review") for item in items)  # numbers validated
    sent = json.loads(groq.requests[0]["messages"][1]["content"])["strings"]
    assert not any("5,00,000" in s or "590" in s for s in sent)  # values never sent to the model
    assert groq.requests[0]["response_format"] == {"type": "json_object"} and groq.requests[0]["temperature"] == 0


def test_hindi_cleanup_rules_still_apply(groq) -> None:
    out = translation.translate_sections("doc-1", "hi", SECTIONS)[0]["items"][2]["text"]
    assert "वस्तु एवं सेवा कर" in out and "GST" not in out


def test_dropped_placeholder_is_retried_individually(groq) -> None:
    groq.drop_placeholder_once = True
    result = translation.translate_sections("doc-1", "hi", SECTIONS)
    assert len(groq.requests) == 2  # one batch + one single-string retry
    assert "₹5,00,000" in result[0]["items"][0]["text"]


def test_second_document_reuses_cache(groq) -> None:
    translation.translate_sections("doc-1", "hi", SECTIONS)
    translation.translate_sections("doc-2", "hi", SECTIONS)
    assert len(groq.requests) == 1


def test_rate_limit_is_retried(groq) -> None:
    groq.status_queue = [(429, {"retry-after": "1"}), (429, {})]
    result = translation.translate_sections("doc-1", "hi", SECTIONS)
    assert len(groq.requests) == 3 and "₹590" in result[0]["items"][2]["text"]


@pytest.mark.parametrize("status,expected", [(401, "rejected the API key"), (413, "too large"), (503, "temporarily unavailable")])
def test_errors_are_actionable_and_never_leak_the_key(groq, status, expected) -> None:
    groq.status_queue = [(status, {})] * 5
    with pytest.raises(translation.TranslationError) as error:
        translation.translate_sections("doc-1", "hi", SECTIONS)
    assert expected in str(error.value) and "test-groq-key" not in str(error.value)


def test_decommissioned_model_falls_back_automatically(groq, monkeypatch) -> None:
    monkeypatch.setenv("FINCLAUSE_GROQ_MODEL", "old-model")
    groq.decommissioned = {"old-model"}
    groq.models = ["openai/gpt-oss-120b", "whisper-large-v3"]
    result = translation.translate_sections("doc-1", "hi", SECTIONS)
    assert groq.requests[-1]["model"] == "openai/gpt-oss-120b"
    assert "₹5,00,000" in result[0]["items"][0]["text"]


def test_two_phase_evidence_with_groq(groq) -> None:
    brief = translation.translate_sections("doc-1", "kn", SECTIONS, include_evidence=False)
    assert brief[0]["items"][2]["evidence"] == ["Clause 3 says 4%.", "Clause 7 says 5%."]
    full = translation.translate_sections("doc-1", "kn", SECTIONS, include_evidence=True)
    assert full[0]["items"][2]["evidence"][0].startswith("ಕನ್ನಡ")


def test_reasoning_models_get_low_effort_and_model_is_resolved_once(groq) -> None:
    translation.translate_sections("doc-1", "hi", SECTIONS)
    body = groq.requests[0]
    assert body["model"] == "openai/gpt-oss-120b" and body["reasoning_effort"] == "low"
    assert groq_translation._model_options("qwen/qwen3.8-27b") == {"reasoning_effort": "none"}
    assert groq_translation._model_options("llama-3.3-70b-versatile") == {}


def test_doubled_monthly_word_is_collapsed() -> None:
    assert translation._clean_output("मासिक EMI ₹16,607 है", "hi-IN") == "मासिक किस्त ₹16,607 है"
    assert translation._clean_output("ಮಾಸಿಕ EMI ₹16,607", "kn-IN") == "ಮಾಸಿಕ ಕಂತು ₹16,607"


def test_rate_limited_model_spills_over_to_another_model(groq) -> None:
    """Each Groq model has its own per-minute budget: a 429 moves the batch to the next model at once."""
    groq.status_queue = [(429, {"x-ratelimit-reset-tokens": "30s"})]
    start = __import__("time").perf_counter()
    result = translation.translate_sections("doc-1", "hi", SECTIONS)
    elapsed = __import__("time").perf_counter() - start
    assert [r["model"] for r in groq.requests] == ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]
    assert elapsed < 5  # did not wait the 30 s cool-down
    assert "₹5,00,000" in result[0]["items"][0]["text"]


def test_reset_header_parsing() -> None:
    assert groq_translation._parse_reset("7.66s") == 7.66
    assert groq_translation._parse_reset("1m2.5s") == 62.5
    assert groq_translation._parse_reset("250ms") == 0.25
    assert groq_translation._parse_reset("3") == 3.0
