"""Strict configuration; defaults are CPU and validation-only execution."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class EngineConfig:
    seed: int = 42
    device: str = "cpu"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    nli_model: str = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"
    embedding_revision: str = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    nli_revision: str = "6f5cf0a2b59cabb106aca4c287eed12e357e90eb"
    cache_dir: str = ".cache/finclause"
    batch_size: int = 16
    top_k: int = 5
    similarity_threshold: float = 0.55
    low_confidence_threshold: float = 0.60
    contradiction_threshold: float = 0.80
    local_files_only: bool = True
    #: Maximum candidate clause pairs scored by NLI per document (0 = no limit). When set, the most
    #: semantically similar pairs are scored first, so the strongest candidates are always checked.
    max_nli_pairs: int = 0

    def __post_init__(self) -> None:
        if self.device not in {"cpu", "cuda", "auto"}:
            raise ValueError("device must be cpu, cuda or auto")
        if type(self.seed) is not int or not 0 <= self.seed < 2**32:
            raise ValueError("seed must be a uint32 integer")
        for name in ("batch_size", "top_k"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("similarity_threshold", "low_confidence_threshold", "contradiction_threshold"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if type(self.max_nli_pairs) is not int or self.max_nli_pairs < 0:
            raise ValueError("max_nli_pairs must be a non-negative integer")
        if type(self.local_files_only) is not bool:
            raise ValueError("local_files_only must be a boolean")
        for name in ("embedding_model", "nli_model", "embedding_revision", "nli_revision", "cache_dir"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")

    @classmethod
    def from_yaml(cls, path: str | Path) -> EngineConfig:
        import yaml

        with Path(path).open(encoding="utf-8") as stream:
            value = yaml.safe_load(stream)
        if not isinstance(value, dict):
            raise ValueError("Configuration must be a mapping")
        unknown = set(value) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Unknown configuration keys: {sorted(unknown)}")
        return cls(**value)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

