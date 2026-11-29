"""Small, dependency-free embeddings for the public demo deployment.

This is intentionally lexical rather than a replacement for a production
embedding model.  It keeps uploads and retrieval functional without loading
PyTorch or requiring paid hosted-inference credits.
"""

from __future__ import annotations

import hashlib
import math
import re

from langchain_core.embeddings import Embeddings


class DemoEmbeddings(Embeddings):
    """A stable 384-dimensional hashing embedding suitable for demo RAG."""

    dimension = 384

    def _embed(self, text: str) -> list[float]:
        values = [0.0] * self.dimension
        # Whole words capture the useful terms in short document questions;
        # short character fragments make spelling variants a little friendlier.
        words = re.findall(r"[a-z0-9]{2,}", text.lower())
        features = words + [word[i : i + 3] for word in words for i in range(len(word) - 2)]

        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            number = int.from_bytes(digest, "big")
            index = number % self.dimension
            values[index] += 1.0 if number & 1 else -1.0

        magnitude = math.sqrt(sum(value * value for value in values))
        return [value / magnitude for value in values] if magnitude else values

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
