"""Local text embeddings. No external API: the model runs on CPU from the model_cache volume."""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from collections.abc import Sequence
from functools import lru_cache

import numpy as np

log = logging.getLogger(__name__)


class Embedder(ABC):
    name: str
    dim: int

    @abstractmethod
    def encode(self, texts: Sequence[str]) -> np.ndarray:
        """Return an (n, dim) float32 array of L2-normalized vectors."""


class SentenceTransformerEmbedder(Embedder):
    """Loads the model on first use, so importing this module or building deps stays cheap."""

    dim = 384

    def __init__(self, model_name: str, batch_size: int = 32) -> None:
        self.name = model_name
        self.batch_size = batch_size
        self._model = None
        self._lock = threading.Lock()

    def _load(self):  # type: ignore[no-untyped-def]
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                log.info("loading embedding model", extra={"model": self.name})
                self._model = SentenceTransformer(self.name, device="cpu")
                dim = self._model.get_embedding_dimension()
                if dim != self.dim:
                    raise RuntimeError(f"embedding model returns {dim} dimensions, the schema expects {self.dim}")
        return self._model

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        model = self._load()
        vecs = model.encode(
            list(texts),
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vecs, dtype=np.float32)


@lru_cache
def get_embedder(model_name: str, batch_size: int = 32) -> Embedder:
    return SentenceTransformerEmbedder(model_name, batch_size)
