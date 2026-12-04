"""Small vector store (FAISS if installed, otherwise the equivalent numpy dot product) + top-k retrieval."""
from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from .corpus import Chunk, build_chunks

DEFAULT_TOP_K = 8


class Retriever:
    # Initializes a new Retriever instance.
    def __init__(self, embedder, chunks: Optional[List[Chunk]] = None, top_k: int = DEFAULT_TOP_K):
        self.embedder, self.top_k = embedder, top_k
        self.chunks = chunks or build_chunks()
        self.matrix = embedder.passages([c.text for c in self.chunks])
        try:
            import faiss
            self.index = faiss.IndexFlatIP(self.matrix.shape[1])
            self.index.add(self.matrix)
        except ImportError:
            self.index = None

    # Handles search.
    def search(self, query: str, k: Optional[int] = None) -> List[Tuple[Chunk, float]]:
        k = min(k or self.top_k, len(self.chunks))
        q = self.embedder.query(query)
        if self.index is not None:
            scores, ids = self.index.search(q[None, :], k)
            return [(self.chunks[i], float(s)) for i, s in zip(ids[0], scores[0])]
        scores = self.matrix @ q
        return [(self.chunks[i], float(scores[i])) for i in np.argsort(-scores)[:k]]
