"""Latency-related behaviour of the Sarvam translation layer (no network: Sarvam is simulated)."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from sarvamai.core.api_error import ApiError

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from person3_integration import translation


class FakeSarvam:
    """Records calls; 'translates' by prefixing, keeping placeholders intact."""

    def __init__(self, delay: float = 0.0) -> None:
        self.calls: list[str] = []
        self.delay = delay
        self.active = 0
        self.peak = 0
        self.lock = threading.Lock()
        self.text = self

    def translate(self, **kwargs):
        with self.lock:
            self.calls.append(kwargs["input"])
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            time.sleep(self.delay)
            return SimpleNamespace(translated_text="HI:" + kwargs["input"])
        finally:
            with self.lock:
                self.active -= 1


@pytest.fixture
def fake(monkeypatch, tmp_path):
    client = FakeSarvam()
    monkeypatch.setattr(translation, "_client", lambda: (client, "mayura:v1", "formal"))
    monkeypatch.setenv("FINCLAUSE_TRANSLATION_PROVIDER", "sarvam")
    monkeypatch.setenv("FINCLAUSE_TRANSLATION_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(translation, "_RETRY_BACKOFF_SECONDS", (0.0, 0.0))
    translation.clear_memory_cache()
    yield client
    translation.clear_memory_cache()


def sections(evidence: bool = True, tag: str = "") -> list[dict]:
    item = {"id": "a", "text": f"The penalty is ₹590 per failed attempt{tag}.", "sources": []}
    if evidence:
        item["evidence"] = ["Clause 3 says 4%." + tag, "Clause 7 says 5%." + tag]
    return [
        {"id": "loan", "title": "Your loan and interest", "items": [item]},
        {"id": "charges", "title": "Your loan and interest", "items": [{"id": "b", "text": "Same sentence.", "sources": []},
                                                                    {"id": "c", "text": "Same sentence.", "sources": []}]},
    ]


def test_duplicate_strings_are_translated_once(fake) -> None:
    result = translation.translate_sections("doc-1", "hi", sections(evidence=False))
    assert sorted(fake.calls) == sorted(set(fake.calls))  # no string sent twice
    assert len(fake.calls) == 3  # title (once), penalty sentence, "Same sentence." (once)
    assert result[1]["items"][0]["text"] == result[1]["items"][1]["text"] == "HI:Same sentence."


def test_cache_is_shared_across_documents_and_survives_restart(fake) -> None:
    translation.translate_sections("doc-1", "hi", sections())
    first = len(fake.calls)
    translation.translate_sections("doc-2", "hi", sections())  # different document, same sentences
    assert len(fake.calls) == first
    translation.clear_memory_cache()  # simulate a server restart (disk cache remains)
    translation.translate_sections("doc-3", "hi", sections())
    assert len(fake.calls) == first
    files = list((Path(translation._TranslationCache._directory())).glob("hi-IN-*.jsonl"))
    assert len(files) == 1 and files[0].read_text(encoding="utf-8").count("\n") == first


def test_cache_can_be_disabled(fake, monkeypatch) -> None:
    monkeypatch.setenv("FINCLAUSE_TRANSLATION_CACHE", "off")
    translation.translate_sections("doc-1", "hi", sections())
    translation.clear_memory_cache()
    before = len(fake.calls)
    translation.translate_sections("doc-1", "hi", sections())
    assert len(fake.calls) == 2 * before


def test_translations_with_changed_numbers_are_not_cached(fake, monkeypatch) -> None:
    fake.translate = lambda **kw: (fake.calls.append(kw["input"]), SimpleNamespace(translated_text="changed 999"))[1]
    translation._translate_many(["Pay ₹590 now."], "hi-IN")
    translation._translate_many(["Pay ₹590 now."], "hi-IN")
    # each attempt = 1 request + fallback pieces; two initial requests means it was asked again (not cached)
    assert len([c for c in fake.calls if c.startswith("Pay [[")]) == 2


def test_two_phase_evidence(fake) -> None:
    brief = translation.translate_sections("doc-1", "hi", sections(), include_evidence=False)
    assert brief[0]["items"][0]["evidence"] == ["Clause 3 says 4%.", "Clause 7 says 5%."]  # left in English
    calls_after_brief = len(fake.calls)
    full = translation.translate_sections("doc-1", "hi", sections(), include_evidence=True)
    assert full[0]["items"][0]["evidence"][0].startswith("HI:")
    assert len(fake.calls) - calls_after_brief == 2  # only the two evidence strings were added


def test_long_text_chunks_are_translated_in_parallel(fake) -> None:
    fake.delay = 0.3
    long_text = ("This clause explains the charges in detail. " * 70).strip()  # ~3,100 chars -> 4 chunks
    start = time.perf_counter()
    out = translation._translate_many([long_text], "hi-IN")[0]
    elapsed = time.perf_counter() - start
    assert len(fake.calls) >= 4 and all(len(c) <= 1000 for c in fake.calls)
    assert fake.peak >= 4 and elapsed < 0.3 * 2.5  # parallel, not 4 x 0.3 s in sequence
    assert out.count("HI:") == len(fake.calls)


def test_concurrent_requests_share_in_flight_work(fake) -> None:
    fake.delay = 0.3
    results: list[list[str]] = []
    threads = [threading.Thread(target=lambda: results.append(translation._translate_many(["Shared sentence."], "hi-IN")))
               for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fake.calls.count("Shared sentence.") == 1
    assert results == [["HI:Shared sentence."]] * 3


def test_rate_limit_is_retried_before_failing(fake, monkeypatch) -> None:
    attempts = {"n": 0}

    def flaky(**kwargs):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ApiError(headers={}, status_code=429, body={})
        return SimpleNamespace(translated_text="HI:" + kwargs["input"])

    fake.translate = flaky
    assert translation._translate_request("Hello", "hi-IN") == "HI:Hello"
    assert attempts["n"] == 3


def test_client_errors_are_not_retried(fake) -> None:
    attempts = {"n": 0}

    def forbidden(**_kwargs):
        attempts["n"] += 1
        raise ApiError(headers={}, status_code=403, body={})

    fake.translate = forbidden
    with pytest.raises(translation.TranslationError, match="rejected the API key"):
        translation._translate_request("Hello", "hi-IN")
    assert attempts["n"] == 1


def test_sentence_aware_chunking_keeps_amounts_whole() -> None:
    text = ("The fee is Rs. 500 per instance. " * 40).strip()
    chunks = translation._split_chunks(text)
    assert all(len(c) <= 1000 for c in chunks) and " ".join(chunks) == text
    assert all(c.endswith(".") for c in chunks[:-1])  # split at sentence ends, never inside "Rs. 500"
