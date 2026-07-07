"""Text embedding layer.

The rest of the app depends only on the small `Embedder` protocol, not on
sentence-transformers directly. This keeps the ML dependency at the edge
of the system, which means:

  * tests can inject a fast, deterministic fake embedder (no model
    download, no GPU/CPU inference in CI), and
  * swapping the model (or moving to an external embedding API) touches
    exactly one class.

The heavy import happens lazily inside the concrete class so that simply
importing the app (e.g. in tests) does not load PyTorch.
"""

from functools import lru_cache
from typing import Protocol, Sequence

import numpy as np

DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Return one L2-normalized vector per input text, shape (n, dim)."""
        ...


class SentenceTransformerEmbedder:
    """Embedder backed by a local sentence-transformers model.

    all-MiniLM-L6-v2 is small (~90 MB, 384 dims), fast on CPU, and a solid
    general-purpose semantic similarity model — a good fit for a prototype.
    """

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        # Lazy import: only pay the torch import cost when actually used.
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        return self._model.encode(
            list(texts),
            normalize_embeddings=True,  # unit vectors => cosine == dot product
            convert_to_numpy=True,
        )


@lru_cache(maxsize=1)
def get_default_embedder() -> SentenceTransformerEmbedder:
    """Process-wide singleton; the model is loaded once on first use."""
    return SentenceTransformerEmbedder()
