"""Pinned MiniLM embeddings, token-aware chunking and persistent content-keyed cache."""
import hashlib
import json
import logging
import uuid
from pathlib import Path

import numpy as np

from .config import EngineConfig

log = logging.getLogger(__name__)


class MiniLMEncoder:
    """Long clauses use length-weighted pooled token chunks rather than silent truncation."""
    def __init__(self, config: EngineConfig):
        from sentence_transformers import SentenceTransformer
        import torch
        self.config = config
        device = ('cuda' if torch.cuda.is_available() else 'cpu') if config.device == 'auto' else config.device
        self.model = SentenceTransformer(config.embedding_model, revision=config.embedding_revision,
            device=device, cache_folder=config.cache_dir, local_files_only=config.local_files_only)
        self.cache = Path(config.cache_dir) / 'embeddings'
        self.cache.mkdir(parents=True, exist_ok=True)
        self.identity = json.dumps([config.embedding_model, config.embedding_revision,
                                    self.model.max_seq_length, 'weighted-token-chunks-v1'])

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        vectors = []
        tokenizer = self.model.tokenizer
        for text in texts:
            key = hashlib.sha256((self.identity + text).encode()).hexdigest()
            path = self.cache / (key + '.npy')
            if path.exists():
                vector = np.load(path, allow_pickle=False)
            else:
                ids = tokenizer.encode(text, add_special_tokens=False)
                size = self.model.max_seq_length - tokenizer.num_special_tokens_to_add(False)
                chunks = [ids[i:i + size] for i in range(0, len(ids), size)] or [[]]
                strings = [tokenizer.decode(chunk, skip_special_tokens=True) for chunk in chunks]
                encoded = self.model.encode(strings, batch_size=self.config.batch_size,
                    normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True)
                vector = np.average(encoded, axis=0, weights=[max(1, len(c)) for c in chunks])
                vector = np.asarray(vector / max(np.linalg.norm(vector), 1e-12), dtype=np.float32)
                temp = path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
                with temp.open('wb') as stream:
                    np.save(stream, vector, allow_pickle=False)
                temp.replace(path)
            if vector.shape != (384,) or not np.isfinite(vector).all():
                raise ValueError(f'Invalid embedding cache entry: {path}')
            vectors.append(vector)
        return np.ascontiguousarray(vectors, dtype=np.float32)
