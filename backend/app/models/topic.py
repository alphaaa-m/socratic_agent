import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.document_chunk import DocumentChunk
    from app.models.learning_session import LearningSession
    from app.models.subject import Subject


class Topic(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("subject_id", "normalized_name"),
        Index("ix_topics_subject_id", "subject_id"),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)

    subject: Mapped["Subject"] = relationship(back_populates="topics")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        secondary="topic_chunks", back_populates="topics", passive_deletes=True
    )
    sessions: Mapped[list["LearningSession"]] = relationship(back_populates="topic")
