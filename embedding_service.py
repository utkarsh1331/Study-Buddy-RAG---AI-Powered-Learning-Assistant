import os
import logging
from typing import List
from sqlalchemy import create_engine

logger = logging.getLogger("embedding_service")
logger.setLevel(logging.INFO)

try:
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_postgres import PGVector
except Exception:
    HuggingFaceEmbeddings = None
    PGVector = None

DATABASE_URL = os.environ.get("DATABASE_URL")


def _get_embeddings():
    model = os.environ.get("EMBEDDING_MODEL") or os.environ.get("EMBEDDING_MODEL_TEXT") or "all-MiniLM-L6-v2"
    if HuggingFaceEmbeddings:
        return HuggingFaceEmbeddings(model_name=model)
    raise RuntimeError("HuggingFaceEmbeddings not available in environment")


def store_documents_embeddings(documents: List, collection_name: str = "study_buddy_vectors") -> int:
    """Store documents into PGVector using configured embeddings.
    Returns number of stored vectors (best-effort).
    """
    try:
        if not PGVector:
            raise RuntimeError("PGVector backend not installed")

        if not DATABASE_URL:
            raise RuntimeError("DATABASE_URL not set")

        # Support separate embeddings for text and images (hybrid retrieval)
        text_docs = [d for d in documents if not (getattr(d, 'metadata', {}) or {}).get('is_image')]
        image_docs = [d for d in documents if (getattr(d, 'metadata', {}) or {}).get('is_image')]

        total = 0

        # Text embeddings
        if text_docs:
            embeddings = _get_embeddings()
            PGVector.from_documents(
                embedding=embeddings,
                documents=text_docs,
                collection_name=collection_name,
                connection=DATABASE_URL,
                use_jsonb=True,
            )
            total += len(text_docs)

        # Image embeddings (optional separate model)
        if image_docs:
            img_model = os.environ.get("EMBEDDING_MODEL_IMAGE")
            if img_model and HuggingFaceEmbeddings:
                img_embeddings = HuggingFaceEmbeddings(model_name=img_model)
            else:
                # fallback to same text embeddings
                img_embeddings = _get_embeddings()

            PGVector.from_documents(
                embedding=img_embeddings,
                documents=image_docs,
                collection_name=collection_name,
                connection=DATABASE_URL,
                use_jsonb=True,
            )
            total += len(image_docs)

        logger.info(f"Stored {total} documents into collections with base name {collection_name}")
        return total
    except Exception as e:
        logger.exception("Failed to store embeddings: %s", e)
        raise
