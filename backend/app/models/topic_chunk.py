from sqlalchemy import Column, ForeignKey, Table

from app.database.base import Base

topic_chunks = Table(
    "topic_chunks",
    Base.metadata,
    Column("topic_id", ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "chunk_id", ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True
    ),
)
