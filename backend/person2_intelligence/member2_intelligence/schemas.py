"""Versioned, lossless JSON input boundary without third-party validation frameworks."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

SCHEMA_VERSION = "1.0"


class SchemaError(ValueError):
    """An input failed validation; messages include the failing field path."""


class Category(str, Enum):
    INTEREST_RATE = "INTEREST_RATE"
    PROCESSING_FEE = "PROCESSING_FEE"
    LATE_PAYMENT_PENALTY = "LATE_PAYMENT_PENALTY"
    FORECLOSURE_PREPAYMENT_CHARGE = "FORECLOSURE_PREPAYMENT_CHARGE"
    ADDITIONAL_FEE = "ADDITIONAL_FEE"
    REPAYMENT_CONDITION = "REPAYMENT_CONDITION"
    VARIABLE_INTEREST_RATE = "VARIABLE_INTEREST_RATE"
    OTHER_FINANCIAL_OBLIGATION = "OTHER_FINANCIAL_OBLIGATION"
    NON_FINANCIAL = "NON_FINANCIAL"


def _text(value: Any, path: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{path}: expected a non-empty string")


def _json(value: Any, path: str) -> None:
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise SchemaError(f"{path}: must contain finite JSON values") from exc


def validate_clause(value: Any, path: str) -> None:
    """Validate required fields while retaining optional upstream metadata verbatim."""
    if not isinstance(value, dict):
        raise SchemaError(f"{path}: expected an object")
    for key in ("clause_id", "text"):
        _text(value.get(key), f"{path}.{key}")
    page = value.get("page_number")
    if type(page) is not int or page < 1:
        raise SchemaError(f"{path}.page_number: expected a positive integer")
    heading = value.get("section_heading")
    if heading is not None and not isinstance(heading, str):
        raise SchemaError(f"{path}.section_heading: expected a string or null")
    entities = value.get("entities", [])
    if not isinstance(entities, list):
        raise SchemaError(f"{path}.entities: expected a list; omit if unavailable")
    for i, entity in enumerate(entities):
        if not isinstance(entity, dict):
            raise SchemaError(f"{path}.entities[{i}]: expected an object")
        _text(entity.get("type"), f"{path}.entities[{i}].type")
        if "value" not in entity or entity["value"] is None:
            raise SchemaError(f"{path}.entities[{i}].value: required")
    # source_location is intentionally opaque: Person 1 owns its coordinate format.
    _json(value, path)


def _document(value: Any, path: str) -> None:
    if not isinstance(value, dict):
        raise SchemaError(f"{path}: expected an object")
    _text(value.get("document_id"), f"{path}.document_id")
    if "document_name" in value:
        _text(value["document_name"], f"{path}.document_name")
    clauses = value.get("clauses")
    if not isinstance(clauses, list):
        raise SchemaError(f"{path}.clauses: expected a list")
    ids: set[str] = set()
    for i, clause in enumerate(clauses):
        validate_clause(clause, f"{path}.clauses[{i}]")
        if clause["clause_id"] in ids:
            raise SchemaError(f"{path}.clauses[{i}].clause_id: duplicate ID")
        ids.add(clause["clause_id"])
    _json(value, path)


@dataclass(frozen=True)
class DocumentInput:
    """Validated defensive snapshot. Use to_dict() to obtain a mutable copy."""

    _payload: dict[str, Any]

    def __post_init__(self) -> None:
        _document(self._payload, "document")
        kfs = self._payload.get("kfs")
        if kfs is not None:
            _document(kfs, "document.kfs")
            if "kfs" in kfs:
                raise SchemaError("document.kfs: nested KFS is not supported")
            if kfs.get("associated_document_id") != self._payload["document_id"]:
                raise SchemaError("document.kfs.associated_document_id: must match agreement document_id")
            if kfs["document_id"] == self._payload["document_id"]:
                raise SchemaError("document.kfs.document_id: must differ from agreement ID")
        object.__setattr__(self, "_payload", copy.deepcopy(self._payload))

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> DocumentInput:
        return cls(value)

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._payload)

    @property
    def document_id(self) -> str:
        return self._payload["document_id"]

