"""Embedding model factory -- Phase 7 (docs §17.5).

Build the HuggingFace embedding model once and reuse it.
"""

import logging
from functools import lru_cache

logger = logging.getLogger(__name__)


def get_embeddings(settings):
    """Return a cached HuggingFaceEmbeddings instance.

    The model is downloaded on first call.  Subsequent calls return the same
    object (it is thread-safe for read-only embed calls).
    """
    return _load_embeddings(settings.embedding_model)


@lru_cache(maxsize=4)
def _load_embeddings(model_name: str):
    from langchain_huggingface import HuggingFaceEmbeddings

    logger.info("loading embedding model %s", model_name)
    return HuggingFaceEmbeddings(model_name=model_name)
