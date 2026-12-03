"""Grounded plain-English explanation generator for loan agreement clauses."""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

from finclause_extraction.summary.simplifier import simplify_text as m1_simplify_text

from .validator import ValidationResult, validate_explanation

log = logging.getLogger(__name__)

# Additional non-destructive phrasing improvements applied on top of Member 1's simplify_text.
_EXTRA_PLAIN_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bin the event of foreclosure\b", re.I), "if you close the loan early (foreclosure)"),
    (re.compile(r"\bin the event of pre-?payment\b", re.I), "if you pay back part or all of the loan early"),
    (re.compile(r"\boutstanding principal(?:\s+amount)?\b", re.I), "remaining loan amount"),
    (re.compile(r"\bprincipal(?:\s+amount)?\s+outstanding\b", re.I), "remaining loan amount"),
    (re.compile(r"\bshall be payable\b", re.I), "must be paid"),
    (re.compile(r"\bis payable\b", re.I), "must be paid"),
    (re.compile(r"\bfailing which\b", re.I), "if you do not"),
    (re.compile(r"\bper annum\b", re.I), "per year"),
    (re.compile(r"\bp\.?\s?a\.?\b", re.I), "per year"),
    (re.compile(r"\bper mensem\b|\bp\.?\s?m\.?\b", re.I), "per month"),
    (re.compile(r"\bdishonou?r of (?:cheque|nach|ecs|mandate)\b", re.I), "bounced payment or failed auto-debit"),
    (re.compile(r"\badditional charge of\b", re.I), "extra charge of"),
    (re.compile(r"\bpenal interest\b", re.I), "late payment interest"),
]

_FALLBACK_NOTICE = (
    "A simplified rewrite could not reliably preserve every figure or condition, "
    "so the original wording is shown below for accuracy."
)


@dataclass
class ExplanationResult:
    """Plain-English clause explanation paired with validation metadata."""

    explanation: str
    method: str  # "flan_t5" | "llm_api" | "rule_grounded" | "original_fallback"
    validation: ValidationResult
    fallback_used: bool = False
    fallback_message: Optional[str] = None
    m1_simplified_text: Optional[str] = None


class ClauseExplainer:
    """Generates and validates plain-English explanations grounded in original clauses."""

    def __init__(
        self,
        *,
        use_flan_t5: bool = True,
        flan_model_name: str = "google/flan-t5-base",
        local_files_only: bool = True,
        cache_dir: Optional[str] = None,
        use_llm_api: bool = True,
        nli_predictor: Any = None,
    ) -> None:
        self.use_flan_t5 = use_flan_t5
        self.flan_model_name = flan_model_name
        self.local_files_only = local_files_only
        self.cache_dir = cache_dir
        self.use_llm_api = use_llm_api
        self.nli_predictor = nli_predictor

        self._t5_tokenizer: Any = None
        self._t5_model: Any = None
        self._t5_attempted: bool = False
        self.flan_available: bool = False
        self.flan_status_reason: str = "Not initialized"
        self.last_timings: dict[str, float] = {"generation_seconds": 0.0, "validation_seconds": 0.0,
                                               "validation_cache_hits": 0.0}

    def _ensure_flan_t5(self) -> bool:
        if self._t5_attempted:
            return self.flan_available
        self._t5_attempted = True
        if not self.use_flan_t5:
            self.flan_status_reason = "FLAN-T5 disabled by configuration."
            return False
        try:
            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

            kwargs: dict[str, Any] = {"local_files_only": self.local_files_only}
            if self.cache_dir:
                kwargs["cache_dir"] = self.cache_dir
            self._t5_tokenizer = AutoTokenizer.from_pretrained(self.flan_model_name, **kwargs)
            self._t5_model = AutoModelForSeq2SeqLM.from_pretrained(self.flan_model_name, **kwargs).eval()
            if torch.cuda.is_available():
                self._t5_model = self._t5_model.to("cuda")
            self.flan_available = True
            self.flan_status_reason = f"Loaded {self.flan_model_name}"
        except Exception as exc:
            self.flan_available = False
            self.flan_status_reason = f"{self.flan_model_name} unavailable ({exc.__class__.__name__})"
            log.info("FLAN-T5 unavailable, using grounded rule simplifier: %s", exc)
        return self.flan_available

    def _generate_with_flan_t5(self, clause_text: str) -> Optional[str]:
        if not self._ensure_flan_t5():
            return None
        try:
            import torch

            prompt = (
                "Rewrite this loan agreement clause in simple, clear English for a borrower. "
                "Keep all numbers, monetary amounts, percentages, dates, conditions, and exceptions exact. "
                "Do not add any new facts.\n\n"
                f"Clause: {clause_text}\n\n"
                "Plain English explanation:"
            )
            inputs = self._t5_tokenizer(prompt, return_tensors="pt", truncation=True, max_length=512)
            device = next(self._t5_model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            with torch.inference_mode():
                output_ids = self._t5_model.generate(
                    **inputs,
                    max_new_tokens=160,
                    num_beams=2,
                    do_sample=False,
                    no_repeat_ngram_size=3,
                )
            text = self._t5_tokenizer.decode(output_ids[0], skip_special_tokens=True).strip()
            if len(text.split()) < 4:
                return None
            return text
        except Exception as exc:
            log.warning("FLAN-T5 generation failed: %s", exc)
            return None

    def _generate_with_llm_api(self, clause_text: str) -> Optional[str]:
        if not self.use_llm_api:
            return None
        openai_key = os.environ.get("OPENAI_API_KEY")
        gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not openai_key and not gemini_key:
            return None

        instruction = (
            "Rewrite the following loan agreement clause in clear, everyday English for a borrower. "
            "Preserve every monetary amount, percentage, date, deadline, condition, and exception verbatim in meaning. "
            "Do not invent any information. Return only the plain-English explanation."
        )

        if openai_key:
            try:
                body = json.dumps(
                    {
                        "model": os.environ.get("FINCLAUSE_OPENAI_MODEL", "gpt-4o-mini"),
                        "temperature": 0.0,
                        "messages": [
                            {"role": "system", "content": instruction},
                            {"role": "user", "content": clause_text},
                        ],
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    "https://api.openai.com/v1/chat/completions",
                    data=body,
                    headers={
                        "Authorization": f"Bearer {openai_key}",
                        "Content-Type": "application/json",
                    },
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    return data["choices"][0]["message"]["content"].strip()
            except Exception as exc:
                log.warning("OpenAI explanation call failed, falling back: %s", exc)

        if gemini_key:
            try:
                model_id = os.environ.get("FINCLAUSE_GEMINI_MODEL", "gemini-2.0-flash")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={gemini_key}"
                body = json.dumps(
                    {
                        "contents": [{"parts": [{"text": f"{instruction}\n\nClause: {clause_text}"}]}],
                        "generationConfig": {"temperature": 0.0},
                    }
                ).encode("utf-8")
                req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception as exc:
                log.warning("Gemini explanation call failed, falling back: %s", exc)

        return None

    @staticmethod
    def rule_simplify(clause_text: str, m1_simplified: Optional[str] = None) -> str:
        """Deterministic plain-English rewrite built on Member 1's simplifier."""
        base = m1_simplified or m1_simplify_text(clause_text, glossary=True, strip_marker=True)
        out = base
        for pattern, repl in _EXTRA_PLAIN_RULES:
            out = pattern.sub(repl, out)
        out = re.sub(r"\s{2,}", " ", out).strip()
        if out and out[0].islower():
            out = out[0].upper() + out[1:]
        return out

    def explain(
        self,
        original_text: str,
        *,
        m1_simplified_text: Optional[str] = None,
        validate_with_nli: bool = True,
        validation_cache: Optional[dict[tuple[str, str], ValidationResult]] = None,
    ) -> ExplanationResult:
        """Generate a plain-English explanation and validate it against ``original_text``."""
        cleaned = (original_text or "").strip()
        if not cleaned:
            return ExplanationResult(
                explanation="",
                method="original_fallback",
                validation=ValidationResult(status="Needs Review", checks={"non_empty": False}, issues=["Empty clause text."]),
                fallback_used=True,
                fallback_message=_FALLBACK_NOTICE,
                m1_simplified_text=m1_simplified_text,
            )

        nli = self.nli_predictor if validate_with_nli else None
        generation_seconds = 0.0
        validation_seconds = 0.0
        validation_cache_hits = 0
        def validated(candidate: str):
            nonlocal validation_seconds, validation_cache_hits
            key = (cleaned, candidate)
            if validation_cache is not None and key in validation_cache:
                validation_cache_hits += 1
                return validation_cache[key]
            started = time.perf_counter()
            result = validate_explanation(cleaned, candidate, nli_predictor=nli)
            validation_seconds += time.perf_counter() - started
            if validation_cache is not None:
                validation_cache[key] = result
            return result
        def finish(result: ExplanationResult) -> ExplanationResult:
            self.last_timings["generation_seconds"] += generation_seconds
            self.last_timings["validation_seconds"] += validation_seconds
            self.last_timings["validation_cache_hits"] += validation_cache_hits
            return result

        # 1. Try optional configured external LLM API first, if user configured one.
        started = time.perf_counter()
        api_candidate = self._generate_with_llm_api(cleaned)
        generation_seconds += time.perf_counter() - started
        if api_candidate:
            api_val = validated(api_candidate)
            if api_val.is_verified:
                return finish(ExplanationResult(
                    explanation=api_candidate,
                    method="llm_api",
                    validation=api_val,
                    m1_simplified_text=m1_simplified_text,
                ))

        # 2. Try FLAN-T5-base if available.
        started = time.perf_counter()
        t5_candidate = self._generate_with_flan_t5(cleaned)
        generation_seconds += time.perf_counter() - started
        if t5_candidate:
            t5_val = validated(t5_candidate)
            if t5_val.is_verified:
                return finish(ExplanationResult(
                    explanation=t5_candidate,
                    method="flan_t5",
                    validation=t5_val,
                    m1_simplified_text=m1_simplified_text,
                ))

        # 3. Deterministic grounded rewrite using Member 1's simplifier + extra plain-language rules.
        started = time.perf_counter()
        rule_candidate = self.rule_simplify(cleaned, m1_simplified=m1_simplified_text)
        generation_seconds += time.perf_counter() - started
        rule_val = validated(rule_candidate)
        if rule_val.is_verified:
            return finish(ExplanationResult(
                explanation=rule_candidate,
                method="rule_grounded",
                validation=rule_val,
                m1_simplified_text=m1_simplified_text,
            ))

        # 4. Also check Member 1's unmodified simplified_text directly before falling back to original.
        if m1_simplified_text and m1_simplified_text.strip() != rule_candidate:
            m1_val = validated(m1_simplified_text)
            if m1_val.is_verified:
                return finish(ExplanationResult(
                    explanation=m1_simplified_text.strip(),
                    method="rule_grounded",
                    validation=m1_val,
                    m1_simplified_text=m1_simplified_text,
                ))

        # 5. Reliable fallback: show the original clause clearly with a fallback notice.
        return finish(ExplanationResult(
            explanation=cleaned,
            method="original_fallback",
            validation=rule_val,
            fallback_used=True,
            fallback_message=_FALLBACK_NOTICE,
            m1_simplified_text=m1_simplified_text,
        ))
