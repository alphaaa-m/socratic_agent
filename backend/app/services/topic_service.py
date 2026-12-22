"""Read topic choices supported by indexed course material."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.ids import require_uuid
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.subject import Subject
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks
from app.models.user import User


class TopicService:
    def __init__(self, db: Session):
        self.db = db

    def list_for_subject(self, user: User, subject_id):
        subject_uuid = require_uuid(subject_id, label="subject_id")
        subject = self.db.scalar(
            select(Subject.id).where(
                Subject.id == subject_uuid,
                Subject.is_active.is_(True),
                Subject.visible_to(user.id),
            )
        )
        if subject is None:
            raise NotFoundError("Subject not found.")

        return list(
            self.db.scalars(
                select(Topic)
                .join(topic_chunks, topic_chunks.c.topic_id == Topic.id)
                .join(DocumentChunk, DocumentChunk.id == topic_chunks.c.chunk_id)
                .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
                .where(
                    Topic.subject_id == subject_uuid,
                    KnowledgeDocument.subject_id == subject_uuid,
                    KnowledgeDocument.status == "indexed",
                )
                .distinct()
                .order_by(Topic.name.asc())
            )
        )
