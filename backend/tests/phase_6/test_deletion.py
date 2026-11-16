"""Integration tests for Phase 6 account deletion (FR-ACC-02)."""

import uuid

import pytest
from sqlalchemy import func, select

from app.models import (
    DocumentChunk,
    KnowledgeDocument,
    LearnerAssessment,
    LearnerProfile,
    LearningProgress,
    LearningSession,
    Message,
    Subject,
    User,
)
from tests.phase_1.conftest import register
from tests.phase_2.conftest import authorization_for

pytestmark = pytest.mark.phase6


def _user_table_counts(db, user_id: uuid.UUID):
    return {
        "users": db.scalar(select(func.count()).select_from(User).where(User.id == user_id)) or 0,
        "learner_profiles": db.scalar(
            select(func.count()).select_from(LearnerProfile).where(LearnerProfile.user_id == user_id)
        ) or 0,
        "learning_sessions": db.scalar(
            select(func.count()).select_from(LearningSession).where(LearningSession.user_id == user_id)
        ) or 0,
        "learning_progress": db.scalar(
            select(func.count()).select_from(LearningProgress).where(LearningProgress.user_id == user_id)
        ) or 0,
        "messages": db.scalar(select(func.count()).select_from(Message).where(Message.session_id.in_(
            select(LearningSession.id).where(LearningSession.user_id == user_id)
        ))) or 0,
        "learner_assessments": db.scalar(
            select(func.count()).select_from(LearnerAssessment).join(LearningSession).where(
                LearningSession.user_id == user_id
            )
        ) or 0,
        "custom_subjects": db.scalar(
            select(func.count()).select_from(Subject).where(Subject.owner_id == user_id)
        ) or 0,
    }


def test_delete_account_cascades_all_user_data(client, db):
    account = register(client, email="delete-me@example.com")
    user_id = uuid.UUID(account["id"])
    headers = authorization_for(client, account["email"])

    subject = Subject(name="Owned subject", description="Tests", owner_id=user_id)
    db.add(subject)
    db.flush()
    db.add(LearningProgress(user_id=user_id, subject_id=subject.id, topics_attempted=1))

    session = LearningSession(
        user_id=user_id, subject_id=subject.id, status="active",
        agent_state={"difficulty": 2},
    )
    db.add(session)
    db.flush()

    message = Message(session_id=session.id, sender="student", content="hi", message_type="question")
    db.add(message)
    db.flush()
    db.add(LearnerAssessment(
        session_id=session.id,
        message_id=message.id,
        correctness_score=0.2,
        reasoning_score=0.3,
        confidence_score=0.4,
        difficulty_level=2,
        misconception="example misconception",
    ))
    profile = db.scalar(select(LearnerProfile).where(LearnerProfile.user_id == user_id))
    profile.strengths = [{"name": "fractions", "count": 1, "last_seen_at": "2026-01-01"}]
    document = KnowledgeDocument(
        subject_id=subject.id,
        title="Private notes",
        file_name="notes.txt",
        content_hash="a" * 64,
        uploaded_by=user_id,
    )
    db.add(document)
    db.flush()
    chunk = DocumentChunk(document_id=document.id, content="Private note content", chunk_index=0)
    db.add(chunk)
    db.commit()
    document_id = document.id
    chunk_id = chunk.id

    # Before deletion, data exists.
    before = _user_table_counts(db, user_id)
    assert before["users"] == 1
    assert before["learning_sessions"] == 1

    # Delete via the API.
    response = client.delete("/api/v1/users/me", headers=headers)
    assert response.status_code == 204, response.text

    # After deletion, every table has 0 rows for this user.
    after = _user_table_counts(db, user_id)
    for table, count in after.items():
        assert count == 0, f"Table {table} still has {count} rows after deletion"
    assert db.scalar(select(func.count()).select_from(KnowledgeDocument).where(KnowledgeDocument.id == document_id)) == 0
    assert db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.id == chunk_id)) == 0

    # The user can no longer authenticate.
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": "Secret123"},
    )
    assert login_response.status_code == 401
