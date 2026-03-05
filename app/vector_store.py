"""
vector_store.py — FAISS-backed vector storage and retrieval.

Stores code-chunk embeddings in a flat L2 index and supports
similarity search with metadata retrieval.
"""

from __future__ import annotations

import numpy as np
import faiss


class VectorStore:
    """In-memory FAISS vector store with parallel metadata list."""

    def __init__(self, dimension: int) -> None:
        self.dimension = dimension
        self.index: faiss.IndexFlatL2 = faiss.IndexFlatL2(dimension)
        self._metadata: list[dict] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def size(self) -> int:
        """Number of vectors currently in the index."""
        return self.index.ntotal

    def add_embeddings(
        self, vectors: np.ndarray, metadata_list: list[dict]
    ) -> None:
        """Add *vectors* (2-D float32 array) with corresponding *metadata_list*.

        Raises:
            ValueError: If shapes do not match.
        """
        if vectors.ndim != 2 or vectors.shape[1] != self.dimension:
            raise ValueError(
                f"Expected shape (n, {self.dimension}), got {vectors.shape}"
            )
        if len(vectors) != len(metadata_list):
            raise ValueError(
                "vectors and metadata_list must have the same length"
            )

        self.index.add(vectors.astype(np.float32))
        self._metadata.extend(metadata_list)

    def search(self, query_vector: np.ndarray, top_k: int = 5) -> list[dict]:
        """Find the *top_k* most similar vectors.

        Args:
            query_vector: 1-D float32 array of shape ``(dimension,)``.
            top_k: Number of results to return.

        Returns:
            A list of dicts, each with keys ``score`` (L2 distance) and
            all keys from the stored metadata.
        """
        if self.size == 0:
            return []

        query = query_vector.reshape(1, -1).astype(np.float32)
        distances, indices = self.index.search(query, min(top_k, self.size))

        results: list[dict] = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue
            result = {"score": float(dist)}
            result.update(self._metadata[int(idx)])
            results.append(result)
        return results

    def reset(self) -> None:
        """Clear the index and all metadata."""
        self.index.reset()
        self._metadata.clear()
