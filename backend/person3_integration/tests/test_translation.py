from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from person3_integration import translation


def test_sarvam_sdk_sends_subscription_key_header() -> None:
    captured = {}

    def respond(request: httpx.Request) -> httpx.Response:
        captured["header"] = request.headers.get("api-subscription-key")
        return httpx.Response(200, json={
            "translated_text": "नमस्ते",
            "source_language_code": "en-IN",
            "request_id": "test-request",
        })

    transport = httpx.MockTransport(respond)
    with httpx.Client(transport=transport) as http_client:
        client = SarvamAI(api_subscription_key="test-subscription-key", httpx_client=http_client)
        response = client.text.translate(
            input="Hello",
            source_language_code="en-IN",
            target_language_code="hi-IN",
            model="mayura:v1",
            mode="formal",
        )
    assert captured["header"] == "test-subscription-key"
    assert response.translated_text == "नमस्ते"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (403, "rejected the API key"),
        (402, "credits are exhausted"),
        (429, "rate limiting"),
        (503, "temporarily unavailable"),
    ],
)
def test_sarvam_errors_are_actionable_and_never_echo_credentials(monkeypatch, status, expected) -> None:
    class FakeText:
        @staticmethod
        def translate(**_kwargs):
            raise ApiError(headers={"api-subscription-key": "never-log-this"}, status_code=status,
                           body={"error": "never-log-this"})

    monkeypatch.setattr(translation, "_client", lambda: (SimpleNamespace(text=FakeText()), "mayura:v1", "formal"))
    with pytest.raises(translation.TranslationError) as error:
        translation._translate_request("Sample", "hi-IN")
    assert expected in str(error.value)
    assert "never-log-this" not in str(error.value)


def test_sarvam_network_errors_are_reported_without_details(monkeypatch) -> None:
    class FakeText:
        @staticmethod
        def translate(**_kwargs):
            raise httpx.ConnectError("private request details")

    monkeypatch.setattr(translation, "_client", lambda: (SimpleNamespace(text=FakeText()), "mayura:v1", "formal"))
    with pytest.raises(translation.TranslationError, match="Could not connect to Sarvam") as error:
        translation._translate_request("Sample", "kn-IN")
    assert "private request details" not in str(error.value)


@pytest.mark.parametrize(("language", "locale"), [("hi", "hi-IN"), ("kn", "kn-IN")])
def test_mayura_receives_locale_mode_and_international_numbers(monkeypatch, language, locale) -> None:
    captured = {}

    class FakeText:
        @staticmethod
        def translate(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(translated_text=kwargs["input"])

    monkeypatch.setattr(translation, "_client", lambda: (SimpleNamespace(text=FakeText()), "mayura:v1", "formal"))
    result = translation._translate_request("₹590, 12.50%, 36 months", locale)
    assert result == "₹590, 12.50%, 36 months"
    assert captured["source_language_code"] == "en-IN"
    assert captured["target_language_code"] == locale
    assert captured["model"] == "mayura:v1"
    assert captured["mode"] == "formal"
    assert captured["numerals_format"] == "international"
    assert "[[884731]]" in captured["input"]
    assert "[[884732]]" in captured["input"]
    assert "[[884733]] months" in captured["input"]


def test_marker_survives_sarvam_bracket_reformatting(monkeypatch) -> None:
    class FakeText:
        @staticmethod
        def translate(**_kwargs):
            return SimpleNamespace(translated_text="जुर्माना []884731 रुपये है।")

    monkeypatch.setattr(translation, "_client", lambda: (SimpleNamespace(text=FakeText()), "mayura:v1", "formal"))
    result = translation._translate_request("Penalty ₹590", "hi-IN")
    assert result == "जुर्माना ₹590 है।"


def test_missing_financial_markers_fall_back_to_translating_around_values(monkeypatch) -> None:
    calls = []

    class FakeText:
        @staticmethod
        def translate(**kwargs):
            calls.append(kwargs["input"])
            if "[[" in kwargs["input"]:
                return SimpleNamespace(translated_text="Penalty [] and [].")
            return SimpleNamespace(translated_text=kwargs["input"])

    monkeypatch.setattr(translation, "_client", lambda: (SimpleNamespace(text=FakeText()), "mayura:v1", "formal"))
    source = "Penalty ₹590 and 12.50%."
    assert translation._translate_request(source, "hi-IN") == source
    assert len(calls) == 4
    assert all("[[" not in value for value in calls[1:])


def test_kannada_amount_spacing_and_annual_rate_are_cleaned(monkeypatch) -> None:
    class FakeText:
        @staticmethod
        def translate(**_kwargs):
            return SimpleNamespace(translated_text="ದಂಡವು [[884731]] ಜೊತೆಗೆ ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ ಜೊತೆಗೆ ಪ್ರತಿ ವಿಫಲ ಪ್ರಯತ್ನಕ್ಕೆ ಅನ್ವಯವಾಗುತ್ತದೆ; ಬಡ್ಡಿ [[884732]] [[884733]] ತಿಂಗಳುಗಳಿಗೆ ವರ್ಷಕ್ಕೆ. ಇರುತ್ತದೆ.")

    monkeypatch.setattr(translation, "_client", lambda: (SimpleNamespace(text=FakeText()), "mayura:v1", "formal"))
    result = translation._translate_request("Penalty ₹594 plus GST per failed attempt; 12.50% for 36 months per year", "kn-IN")
    assert result == "ಪ್ರತಿ ವಿಫಲ ಪ್ರಯತ್ನಕ್ಕೆ ₹594 ದಂಡ ಮತ್ತು ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ ಪಾವತಿಸಬೇಕು; ವಾರ್ಷಿಕ ಬಡ್ಡಿದರ 12.50% ಆಗಿದೆ; ಅವಧಿ 36 ತಿಂಗಳುಗಳಿಗೆ."


def test_translation_values_are_flagged_when_financial_numbers_change(monkeypatch) -> None:
    monkeypatch.setattr(translation, "_translate_many", lambda values, _target: ["Tasas", "The amount is ₹950 at 12.50% for 36 months."])
    result = translation.translate_sections("doc-test", "hi", [{
        "id": "loan", "title": "Loan", "items": [{"id": "amount", "text": "The amount is ₹590 at 12.50% for 36 months.", "sources": []}],
    }])
    item = result[0]["items"][0]
    assert item["review"] is True
    assert "translation_warning" in item

