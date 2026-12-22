"""Small helpers for creating indexed topic support in integration tests."""

import uuid

from sqlalchemy.dialects.postgresql import insert

from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks


def make_indexed_topic(db, subject, name=None, content="Reference material for this topic"):
    name = name or f"Test topic {uuid.uuid4().hex[:8]}"
    document = KnowledgeDocument(
        subject_id=subject.id,
        title=f"{name} source",
        file_name="source.txt",
        content_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        status="indexed",
    )
    db.add(document)
    db.flush()
    chunk = DocumentChunk(document_id=document.id, content=content, chunk_index=0)
    topic = Topic(
        subject_id=subject.id,
        name=name,
        normalized_name=" ".join(name.casefold().split()),
    )
    db.add_all([chunk, topic])
    db.flush()
    db.execute(
        insert(topic_chunks).values(topic_id=topic.id, chunk_id=chunk.id).on_conflict_do_nothing()
    )
    db.flush()
    return topic
