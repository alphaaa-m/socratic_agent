"""Cascade and restrict behaviour from Sec 24.4."""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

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


def _user(db, email=None):
    user = User(
        name="Cascade User",
        email=email or f"{uuid.uuid4().hex}@example.com",
        password_hash="x",
    )
    db.add(user)
    db.flush()
    return user


def test_user_deletion_cascades_to_all_related_tables(db):
    user = _user(db, "cascade@example.com")
    subject = Subject(name="Owned subject", description="d", owner_id=user.id)
    db.add(subject)
    db.flush()

    session = LearningSession(user_id=user.id, subject_id=subject.id, status="active")
    db.add(session)
    db.flush()

    student_message = Message(
        session_id=session.id, sender="student", content="hi", message_type="question"
    )
    db.add(student_message)
    db.flush()
    db.add(LearnerAssessment(
        session_id=session.id,
        message_id=student_message.id,
        correctness_score=0.5,
        reasoning_score=0.5,
        confidence_score=0.5,
        difficulty_level=2,
    ))
    db.add(LearningProgress(user_id=user.id, subject_id=subject.id, topics_attempted=1))
    db.add(LearnerProfile(user_id=user.id))
    db.commit()

    user_id = user.id
    session_id = session.id
    message_id = student_message.id
    db.delete(user)
    db.commit()

    assert db.scalar(select(func.count()).select_from(User).where(User.id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearnerProfile).where(
        LearnerProfile.user_id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearningSession).where(
        LearningSession.user_id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearningProgress).where(
        LearningProgress.user_id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(Message).where(
        Message.session_id == session_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearnerAssessment).where(
        LearnerAssessment.message_id == message_id)) == 0
    assert db.scalar(select(func.count()).select_from(Subject).where(
        Subject.owner_id == user_id)) == 0


def test_document_deletion_cascades_to_chunks(db):
    subject = Subject(name="Chunk cascade subject", description="d")
    db.add(subject)
    db.flush()
    document = KnowledgeDocument(
        subject_id=subject.id,
        title="Notes",
        file_name="notes.txt",
        content_hash="a" * 64,
    )
    db.add(document)
    db.flush()
    db.add_all([
        DocumentChunk(document_id=document.id, content="one", chunk_index=0),
        DocumentChunk(document_id=document.id, content="two", chunk_index=1),
    ])
    db.commit()

    document_id = document.id
    assert db.scalar(select(func.count()).select_from(DocumentChunk).where(
        DocumentChunk.document_id == document_id)) == 2

    db.delete(document)
    db.commit()

    assert db.scalar(select(func.count()).select_from(DocumentChunk).where(
        DocumentChunk.document_id == document_id)) == 0


def test_deleting_a_subject_with_sessions_is_restricted(db):
    user = _user(db)
    subject = Subject(name="In-use subject", description="d")
    db.add(subject)
    db.flush()
    db.add(LearningSession(user_id=user.id, subject_id=subject.id, status="active"))
    db.commit()

    # Bypass the ORM relationship so PostgreSQL itself enforces ON DELETE RESTRICT.
    from sqlalchemy import text

    with pytest.raises(IntegrityError):
        db.execute(text("DELETE FROM subjects WHERE id = :id"), {"id": subject.id})


def test_deleting_an_uploader_sets_uploaded_by_to_null(db):
    uploader = _user(db)
    subject = Subject(name="Uploader subject", description="d")
    db.add(subject)
    db.flush()
    document = KnowledgeDocument(
        subject_id=subject.id,
        title="Notes",
        file_name="notes.txt",
        content_hash="b" * 64,
        uploaded_by=uploader.id,
    )
    db.add(document)
    db.commit()

    document_id = document.id
    db.delete(uploader)
    db.commit()

    db.expire_all()
    stored = db.get(KnowledgeDocument, document_id)
    assert stored is not None
    assert stored.uploaded_by is None
