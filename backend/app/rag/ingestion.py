"""Document ingestion and re-index jobs (docs §17.2 and §17.6)."""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.rag.chunking import split
from app.rag.loaders import load_text
from app.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]


def _mark_failed(session_factory: SessionFactory, document_id: str, error: Exception) -> None:
    try:
        with session_factory() as db:
            doc = db.get(KnowledgeDocument, document_id)
            if doc is None:
                return
            doc.status = "failed"
            # SQLAlchemy exceptions can include entire chunks and vector parameters.
            doc.error_message = (
                str(error)[:500] if isinstance(error, (ValueError, RuntimeError))
                else "Indexing failed. Check backend logs and retry."
            )
            db.commit()
    except Exception:
        logger.exception("failed to mark document %s as failed", document_id)


def ingest_document(
    document_id: str,
    file_content: bytes,
    file_ext: str,
    session_factory: SessionFactory,
    vector_store: VectorStore,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> None:
    """Extract, persist, embed and index a document using independent sessions."""
    added_vector_ids: list[int] = []
    subject_id: str | None = None

    try:
        with session_factory() as db:
            doc = db.get(KnowledgeDocument, document_id)
            if doc is None:
                logger.error("document %s not found; skipping ingestion", document_id)
                return

            subject_id = str(doc.subject_id)
            doc.status = "processing"
            doc.error_message = None
            db.commit()

            text = load_text(file_content, file_ext)
            chunks = split(text, size=chunk_size, overlap=chunk_overlap)
            if not chunks:
                raise ValueError("Document produced no text chunks.")

            chunk_rows = [
                DocumentChunk(document_id=doc.id, content=content, chunk_index=index)
                for index, content in enumerate(chunks)
            ]
            db.add_all(chunk_rows)
            db.flush()
            vector_ids = [row.vector_id for row in chunk_rows]
            contents = [row.content for row in chunk_rows]
            db.commit()

        # PostgreSQL assigns durable IDs before slow embedding work begins.
        added_vector_ids = vector_ids
        vector_store.add(subject_id, vector_ids, contents)

        with session_factory() as db:
            doc = db.get(KnowledgeDocument, document_id)
            if doc is None:
                raise RuntimeError("Document was deleted while it was being indexed.")
            rows = db.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
            )
            for row in rows:
                row.embedding_reference = str(row.vector_id)
            doc.status = "indexed"
            doc.error_message = None
            db.commit()

        logger.info(
            "ingested document %s: %d chunks indexed for subject %s",
            document_id,
            len(vector_ids),
            subject_id,
        )
    except Exception as exc:
        logger.exception("ingestion failed for document %s", document_id)
        if added_vector_ids and subject_id:
            try:
                vector_store.remove(subject_id, added_vector_ids)
            except Exception:
                logger.exception("failed to remove vectors after ingestion error")
        _mark_failed(session_factory, document_id, exc)


def reindex_document(
    document_id: str,
    session_factory: SessionFactory,
    vector_store: VectorStore,
) -> None:
    """Re-embed stored PostgreSQL chunks without requiring the original upload."""
    vector_ids: list[int] = []
    subject_id: str | None = None

    try:
        with session_factory() as db:
            doc = db.get(KnowledgeDocument, document_id)
            if doc is None:
                logger.error("document %s not found; skipping re-index", document_id)
                return
            if doc.status != "processing":
                logger.warning("document %s is not marked processing; skipping re-index", document_id)
                return

            subject_id = str(doc.subject_id)
            rows = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc.id)
                    .order_by(DocumentChunk.chunk_index)
                )
            )
            vector_ids = [row.vector_id for row in rows]
            contents = [row.content for row in rows]

        if not contents:
            raise ValueError("Document has no stored chunks to re-index.")

        vector_store.remove(subject_id, vector_ids)
        vector_store.add(subject_id, vector_ids, contents)

        with session_factory() as db:
            doc = db.get(KnowledgeDocument, document_id)
            if doc is None:
                raise RuntimeError("Document was deleted while it was being re-indexed.")
            for row in db.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
            ):
                row.embedding_reference = str(row.vector_id)
            doc.status = "indexed"
            doc.error_message = None
            db.commit()
    except Exception as exc:
        logger.exception("re-index failed for document %s", document_id)
        if vector_ids and subject_id:
            try:
                vector_store.remove(subject_id, vector_ids)
            except Exception:
                logger.exception("failed to remove vectors after re-index error")
        _mark_failed(session_factory, document_id, exc)
