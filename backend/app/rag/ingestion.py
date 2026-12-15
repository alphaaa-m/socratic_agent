"""Document ingestion and re-index jobs (docs §17.2 and §17.6)."""

import logging
import re
import unicodedata
from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy import delete, exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.agents.schemas import TopicExtraction
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.learning_session import LearningSession
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks
from app.rag.chunking import split
from app.rag.loaders import load_text
from app.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]
TOPIC_BATCH_SIZE = 8


def _normalize_topic_name(name: str) -> str:
    normalized = unicodedata.normalize("NFKC", name).casefold().strip()
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    return " ".join(normalized.split())[:160]


def _extract_topics(gateway, chunks: list[dict]) -> list[dict]:
    if gateway is None or not callable(getattr(gateway, "extract_topics", None)):
        raise RuntimeError("Topic extraction is unavailable.")

    combined: dict[str, dict] = {}
    for start in range(0, len(chunks), TOPIC_BATCH_SIZE):
        batch = chunks[start : start + TOPIC_BATCH_SIZE]
        batch_number = start // TOPIC_BATCH_SIZE + 1
        batch_count = (len(chunks) + TOPIC_BATCH_SIZE - 1) // TOPIC_BATCH_SIZE
        logger.info(
            "extracting document topics (batch=%d/%d, chunk_count=%d)",
            batch_number,
            batch_count,
            len(batch),
        )
        try:
            result = TopicExtraction.model_validate(gateway.extract_topics(batch))
        except Exception as error:
            logger.error(
                "document topic extraction batch failed (batch=%d/%d, error_type=%s, error_code=%s)",
                batch_number,
                batch_count,
                type(error).__name__,
                getattr(error, "code", None) or type(error).__name__,
            )
            raise
        logger.info(
            "document topic extraction batch completed (batch=%d/%d, topic_count=%d)",
            batch_number,
            batch_count,
            len(result.topics),
        )
        allowed_indices = {int(item["chunk_index"]) for item in batch}
        for candidate in result.topics:
            name = " ".join(candidate.name.split()).strip()
            key = _normalize_topic_name(name)
            indices = sorted(set(candidate.chunk_indices) & allowed_indices)
            if not key or len(key) < 2 or not indices:
                continue
            entry = combined.setdefault(
                key,
                {"name": name, "description": candidate.description, "indices": set()},
            )
            entry["indices"].update(indices)
            if not entry["description"] and candidate.description:
                entry["description"] = candidate.description
    return list(combined.values())


def _replace_document_topics(db: Session, doc: KnowledgeDocument, chunks: list[DocumentChunk], extracted: list[dict]) -> None:
    chunk_ids = [chunk.id for chunk in chunks]
    if not chunk_ids:
        return

    previous_topic_ids = list(
        db.scalars(select(topic_chunks.c.topic_id).where(topic_chunks.c.chunk_id.in_(chunk_ids)))
    )
    db.execute(delete(topic_chunks).where(topic_chunks.c.chunk_id.in_(chunk_ids)))
    topics_by_name = {
        topic.normalized_name: topic
        for topic in db.scalars(select(Topic).where(Topic.subject_id == doc.subject_id))
    }
    chunks_by_index = {chunk.chunk_index: chunk for chunk in chunks}

    for candidate in extracted:
        topic = topics_by_name.get(_normalize_topic_name(candidate["name"]))
        if topic is None:
            topic = Topic(
                subject_id=doc.subject_id,
                name=candidate["name"],
                normalized_name=_normalize_topic_name(candidate["name"]),
                description=candidate["description"],
            )
            db.add(topic)
            db.flush()
            topics_by_name[topic.normalized_name] = topic
        elif not topic.description and candidate["description"]:
            topic.description = candidate["description"]

        selected_chunks = [chunks_by_index[index] for index in candidate["indices"] if index in chunks_by_index]
        if selected_chunks:
            db.execute(
                insert(topic_chunks)
                .values([{"topic_id": topic.id, "chunk_id": chunk.id} for chunk in selected_chunks])
                .on_conflict_do_nothing(index_elements=["topic_id", "chunk_id"])
            )

    if previous_topic_ids:
        db.execute(
            delete(Topic).where(
                Topic.id.in_(previous_topic_ids),
                ~exists(select(topic_chunks.c.topic_id).where(topic_chunks.c.topic_id == Topic.id)),
                ~exists(select(LearningSession.id).where(LearningSession.topic_id == Topic.id)),
            )
        )


def _mark_failed(
    session_factory: SessionFactory, document_id: str, error: Exception, stage: str
) -> None:
    try:
        with session_factory() as db:
            doc = db.get(KnowledgeDocument, document_id)
            if doc is None:
                return
            doc.status = "failed"
            error_code = getattr(error, "code", None) or type(error).__name__
            doc.error_message = f"{stage[0].upper() + stage[1:]} failed ({error_code})."[:500]
            db.commit()
    except Exception:
        logger.exception("failed to mark document %s as failed", document_id)


def ingest_document(
    document_id: str,
    file_content: bytes,
    file_ext: str,
    session_factory: SessionFactory,
    vector_store: VectorStore,
    gateway=None,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> None:
    """Extract, persist, embed and index a document using independent sessions."""
    added_vector_ids: list[int] = []
    subject_id: str | None = None
    stage = "document setup"

    try:
        with session_factory() as db:
            doc = db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .with_for_update()
            )
            if doc is None:
                logger.error("document %s not found; skipping ingestion", document_id)
                return

            subject_id = str(doc.subject_id)
            doc.status = "processing"
            doc.error_message = None
            db.commit()

            stage = "PDF text extraction" if file_ext.lower().lstrip(".") == "pdf" else "text extraction"
            text = load_text(file_content, file_ext)
            stage = "text chunking"
            chunks = split(text, size=chunk_size, overlap=chunk_overlap)
            if not chunks:
                raise ValueError("Document produced no text chunks.")

            stage = "chunk persistence"
            doc = db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .with_for_update()
            )
            if doc is None:
                logger.info("document %s was deleted before chunk persistence", document_id)
                return
            chunk_rows = [
                DocumentChunk(document_id=doc.id, content=content, chunk_index=index)
                for index, content in enumerate(chunks)
            ]
            db.add_all(chunk_rows)
            db.flush()
            vector_ids = [row.vector_id for row in chunk_rows]
            contents = [row.content for row in chunk_rows]
            db.commit()

        stage = "topic extraction"
        extracted_topics = _extract_topics(
            gateway,
            [
                {"chunk_index": index, "content": content}
                for index, content in enumerate(contents)
            ],
        )

        stage = "topic persistence"
        with session_factory() as db:
            doc = db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .with_for_update()
            )
            if doc is None:
                raise RuntimeError("Document was deleted while it was being indexed.")
            topic_chunks_for_doc = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc.id)
                    .order_by(DocumentChunk.chunk_index)
                )
            )
            _replace_document_topics(db, doc, topic_chunks_for_doc, extracted_topics)
            db.commit()

        # PostgreSQL assigns durable IDs before slow embedding work begins.
        added_vector_ids = vector_ids
        stage = "embedding and FAISS indexing"
        with session_factory() as db:
            # Hold the row lock while mutating FAISS so deletion either sees and
            # removes these vectors or commits first and prevents this add.
            doc = db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .with_for_update()
            )
            if doc is None:
                raise RuntimeError("Document was deleted while it was being indexed.")
            vector_store.add(subject_id, vector_ids, contents)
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
    except Exception as exc:  # noqa: BLE001 - every pipeline failure must mark the document failed.
        logger.error(
            "document ingestion failed (document_id=%s, stage=%s, error_type=%s, error_code=%s)",
            document_id,
            stage,
            type(exc).__name__,
            getattr(exc, "code", None) or type(exc).__name__,
        )
        if added_vector_ids and subject_id:
            try:
                vector_store.remove(subject_id, added_vector_ids)
            except Exception:
                logger.exception("failed to remove vectors after ingestion error")
        _mark_failed(session_factory, document_id, exc, stage)


def reindex_document(
    document_id: str,
    session_factory: SessionFactory,
    vector_store: VectorStore,
    gateway=None,
) -> None:
    """Re-embed stored PostgreSQL chunks without requiring the original upload."""
    vector_ids: list[int] = []
    subject_id: str | None = None
    stage = "document setup"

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

        stage = "chunk validation"
        if not contents:
            raise ValueError("Document has no stored chunks to re-index.")

        stage = "topic extraction"
        extracted_topics = _extract_topics(
            gateway,
            [
                {"chunk_index": row.chunk_index, "content": row.content}
                for row in rows
            ],
        )

        stage = "topic persistence"
        with session_factory() as db:
            doc = db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .with_for_update()
            )
            if doc is None:
                raise RuntimeError("Document was deleted while it was being re-indexed.")
            rows = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc.id)
                    .order_by(DocumentChunk.chunk_index)
                )
            )
            _replace_document_topics(db, doc, rows, extracted_topics)
            db.commit()

        stage = "embedding and FAISS re-indexing"
        with session_factory() as db:
            doc = db.scalar(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.id == document_id)
                .with_for_update()
            )
            if doc is None:
                raise RuntimeError("Document was deleted while it was being re-indexed.")
            vector_store.remove(subject_id, vector_ids)
            vector_store.add(subject_id, vector_ids, contents)
            for row in db.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
            ):
                row.embedding_reference = str(row.vector_id)
            doc.status = "indexed"
            doc.error_message = None
            db.commit()
    except Exception as exc:  # noqa: BLE001 - every pipeline failure must mark the document failed.
        logger.error(
            "document re-index failed (document_id=%s, stage=%s, error_type=%s, error_code=%s)",
            document_id,
            stage,
            type(exc).__name__,
            getattr(exc, "code", None) or type(exc).__name__,
        )
        if vector_ids and subject_id:
            try:
                vector_store.remove(subject_id, vector_ids)
            except Exception:
                logger.exception("failed to remove vectors after re-index error")
        _mark_failed(session_factory, document_id, exc, stage)
