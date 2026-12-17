"""Limit table access to the backend owner and privileged database roles."""

from alembic import op

revision = "0004_backend_only"
down_revision = "0003_seed_default_subjects"
branch_labels = None
depends_on = None

TABLES = (
    "users",
    "learner_profiles",
    "subjects",
    "learning_sessions",
    "messages",
    "learner_assessments",
    "learning_progress",
    "knowledge_documents",
    "document_chunks",
    "alembic_version",
)


def upgrade() -> None:
    # FastAPI connects as the owner. No browser role needs a policy.
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
