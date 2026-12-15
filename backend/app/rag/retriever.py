"""RAG retriever (docs §17.8).  NullRetriever is the fallback when RAG_ENABLED=false."""

import logging
from uuid import UUID

from sqlalchemy import select

from app.agents.schemas import RetrievedChunk
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.topic_chunk import topic_chunks

logger = logging.getLogger(__name__)


class NullRetriever:
    """Used when RAG_ENABLED=false. Always returns ([], "off")."""

    def retrieve(self, subject_id: str, query: str, topic_id: str | None = None):
        return [], "off"

    def health(self) -> bool:
        return False


class UnavailableRetriever:
    """Keep tutoring available while reporting initialization failures as RAG errors."""

    def retrieve(self, subject_id: str, query: str, topic_id: str | None = None):
        return [], "error"

    def health(self) -> bool:
        return False


class KnowledgeRetriever:
    """Phase 7: FAISS + PostgreSQL two-step retrieval (§17.8).

    The retriever opens its own short database session so that no connection
    stays open during an LLM call (rule R-04).

    ``session_factory`` should be callable returning a context-manager that
    yields a ``Session``.  In production this is ``SessionLocal``; in tests
    it can be a ``contextmanager``-wrapped helper that yields the shared
    test session without closing it.
    """

    def __init__(self, store, session_factory, k: int = 4, min_score: float = 0.35):
        self.store = store
        self.session_factory = session_factory
        self.k = k
        self.min_score = min_score

    def health(self) -> bool:
        return bool(self.store.health())

    def retrieve(self, subject_id: str, query: str, topic_id: str | None = None):
        """Search FAISS, filter by score, look up chunk text in PostgreSQL.

        Never raises: returns ``([], "error")`` on failure.
        """
        if not topic_id:
            # Legacy sessions have no topic. Never broaden their retrieval to
            # every chunk in the subject.
            return [], "empty"
        return self._retrieve(subject_id, query, topic_id=topic_id)

    def retrieve_subject(self, subject_id: str, query: str):
        """Explicit subject-wide retrieval for the admin evaluation harness only."""
        return self._retrieve(subject_id, query, topic_id=None)

    def _retrieve(self, subject_id: str, query: str, topic_id: str | None):
        try:
            hits = [
                (i, s)
                for i, s in self.store.search(subject_id, query, self.k)
                if s >= self.min_score
            ]
            if not hits:
                return [], "empty"

            subject_uuid = UUID(str(subject_id))
            topic_uuid = UUID(str(topic_id)) if topic_id is not None else None

            with self.session_factory() as db:
                statement = (
                    select(
                        DocumentChunk.vector_id,
                        DocumentChunk.id,
                        DocumentChunk.document_id,
                        DocumentChunk.content,
                        KnowledgeDocument.title,
                    )
                    .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
                    .where(
                        DocumentChunk.vector_id.in_([i for i, _ in hits]),
                        KnowledgeDocument.subject_id == subject_uuid,
                        KnowledgeDocument.status == "indexed",
                    )
                )
                if topic_uuid is not None:
                    statement = statement.join(
                        topic_chunks, topic_chunks.c.chunk_id == DocumentChunk.id
                    ).where(topic_chunks.c.topic_id == topic_uuid)
                rows = db.execute(statement).all()

            by_vid = {r.vector_id: r for r in rows}
            chunks = [
                RetrievedChunk(
                    chunk_id=str(r.id),
                    document_id=str(r.document_id),
                    title=r.title,
                    content=r.content,
                    score=score,
                )
                for vid, score in hits
                if (r := by_vid.get(vid))
            ]
            return chunks, ("ok" if chunks else "empty")
        except Exception:
            logger.exception("retrieval failed")
            return [], "error"
