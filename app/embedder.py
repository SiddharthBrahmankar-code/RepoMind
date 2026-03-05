"""
embedder.py — Embedding generation module.

Wraps SentenceTransformers to convert code chunks and queries into
semantic vector representations.
"""

from __future__ import annotations

import numpy as np
from sentence_transformers import SentenceTransformer


DEFAULT_MODEL = "all-MiniLM-L6-v2"


class CodeEmbedder:
    """Generate embeddings for code snippets and user queries."""

    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        self.model = SentenceTransformer(model_name)
        self.dimension: int = self.model.get_sentence_embedding_dimension()  # type: ignore[assignment]

    def embed_chunks(self, chunks: list[dict | object]) -> np.ndarray:
        """Embed a list of code chunks.

        Args:
            chunks: Objects or dicts with a ``content`` attribute/key.

        Returns:
            A 2-D ``numpy`` array of shape ``(len(chunks), dimension)``.
        """
        texts = [
            c["content"] if isinstance(c, dict) else c.content for c in chunks
        ]
        embeddings: np.ndarray = self.model.encode(
            texts, show_progress_bar=True, convert_to_numpy=True
        )
        return embeddings.astype(np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        """Embed a single user query.

        Returns:
            A 1-D ``numpy`` array of shape ``(dimension,)``.
        """
        embedding: np.ndarray = self.model.encode(
            [text], convert_to_numpy=True
        )
        return embedding.astype(np.float32).squeeze()
