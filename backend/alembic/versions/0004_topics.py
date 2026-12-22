"""Add extracted subject topics and session topic selection.

Revision ID: 0004_topics
Revises: 0003_seed_default_subjects
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_topics"
down_revision = "0003_seed_default_subjects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "topics",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("normalized_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
        sa.UniqueConstraint("subject_id", "normalized_name", name=op.f("uq_topics_subject_id_normalized_name")),
    )
    op.create_index("ix_topics_subject_id", "topics", ["subject_id"], unique=False)
    op.create_table(
        "topic_chunks",
        sa.Column("topic_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["chunk_id"], ["document_chunks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("topic_id", "chunk_id", name=op.f("pk_topic_chunks")),
    )
    op.add_column("learning_sessions", sa.Column("topic_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        op.f("fk_learning_sessions_topic_id_topics"),
        "learning_sessions",
        "topics",
        ["topic_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_learning_sessions_topic_id", "learning_sessions", ["topic_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_learning_sessions_topic_id", table_name="learning_sessions")
    op.drop_constraint(op.f("fk_learning_sessions_topic_id_topics"), "learning_sessions", type_="foreignkey")
    op.drop_column("learning_sessions", "topic_id")
    op.drop_table("topic_chunks")
    op.drop_index("ix_topics_subject_id", table_name="topics")
    op.drop_table("topics")
