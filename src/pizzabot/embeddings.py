"""Text -> unit vectors. 'ollama' (bge-m3, default) and 'st' (sentence-transformers multilingual-e5) are
multilingual. 'lexical' is a dependency-free character n-gram fallback for tests / offline smoke runs:
it cannot match Arabic script to French text, so never report results obtained with it as the system's."""
from __future__ import annotations

import math
import os
import zlib
from collections import Counter
from typing import List, Optional

import numpy as np

from .data import normalize
from .llm import LLMError, post_json


# Provides the internal unit helper.
def _unit(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype="float32")
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)


class OllamaEmbedder:
    # Initializes a new OllamaEmbedder instance.
    def __init__(self, model: str = "bge-m3", host: str = "http://localhost:11434"):
        self.model, self.host, self.name = model, host.rstrip("/"), f"ollama:{model}"

    # Provides the internal embed helper.
    def _embed(self, texts: List[str]) -> np.ndarray:
        out: List[List[float]] = []
        for i in range(0, len(texts), 32):
            d = post_json(f"{self.host}/api/embed", {"model": self.model, "input": texts[i:i + 32]})
            if "embeddings" not in d:
                raise LLMError(f"Unexpected embedding reply: {str(d)[:300]}")
            out.extend(d["embeddings"])
        return _unit(np.array(out))

    # Handles passages.
    def passages(self, texts):
        return self._embed(list(texts))

    # Handles query.
    def query(self, text):
        return self._embed([text])[0]


class SentenceTransformerEmbedder:
    # Initializes a new SentenceTransformerEmbedder instance.
    def __init__(self, model: str = "intfloat/multilingual-e5-base"):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as e:
            raise LLMError("pip install sentence-transformers to use EMBED_BACKEND=st") from e
        self.m, self.name = SentenceTransformer(model), f"st:{model}"
        self.e5 = "e5" in model.lower()

    # Handles passages.
    def passages(self, texts):
        return _unit(self.m.encode([("passage: " if self.e5 else "") + t for t in texts]))

    # Handles query.
    def query(self, text):
        return _unit(self.m.encode([("query: " if self.e5 else "") + text]))[0]


class LexicalEmbedder:
    name = "lexical (offline fallback)"
    DIM = 4096

    # Initializes a new LexicalEmbedder instance.
    def __init__(self):
        self.idf = None

    # Provides the internal grams helper.
    def _grams(self, text: str) -> Counter:
        c: Counter = Counter()
        for w in normalize(text).split():
            w = f" {w} "
            for n in (3, 4):
                for i in range(len(w) - n + 1):
                    c[zlib.crc32(w[i:i + n].encode("utf-8")) % self.DIM] += 1
        return c

    # Provides the internal vec helper.
    def _vec(self, c: Counter) -> np.ndarray:
        v = np.zeros(self.DIM, dtype="float32")
        for k, n in c.items():
            v[k] = (1 + math.log(n)) * (self.idf[k] if self.idf is not None else 1.0)
        return v

    # Handles passages.
    def passages(self, texts):
        grams = [self._grams(t) for t in texts]
        df = np.zeros(self.DIM)
        for g in grams:
            df[list(g)] += 1
        self.idf = np.log((1 + len(grams)) / (1 + df)) + 1
        return _unit(np.stack([self._vec(g) for g in grams]))

    # Handles query.
    def query(self, text):
        return _unit(self._vec(self._grams(text))[None, :])[0]


# Creates or computes embedder.
def make_embedder(backend: Optional[str] = None, model: Optional[str] = None):
    backend = (backend or os.environ.get("EMBED_BACKEND", "ollama")).lower()
    model = model or os.environ.get("EMBED_MODEL")
    if backend == "ollama":
        return OllamaEmbedder(model or "bge-m3", os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434"))
    if backend == "st":
        return SentenceTransformerEmbedder(model or "intfloat/multilingual-e5-base")
    if backend == "lexical":
        return LexicalEmbedder()
    raise LLMError(f"Unknown EMBED_BACKEND '{backend}' (use 'ollama', 'st' or 'lexical')")
