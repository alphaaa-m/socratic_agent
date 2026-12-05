"""Every CHECK, UNIQUE and NOT NULL rule in the schema rejects bad data (Sec 24.4)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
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


def _user(db, email=None, **kwargs):
    user = User(
        name=kwargs.pop("name", "Constraint User"),
        email=email or f"{uuid.uuid4().hex}@example.com",
        password_hash=kwargs.pop("password_hash", "x"),
        **kwargs,
    )
    db.add(user)
    db.flush()
    return user


def _subject(db, **kwargs):
    subject = Subject(
        name=kwargs.pop("name", f"Subject {uuid.uuid4().hex}"),
        description=kwargs.pop("description", "d"),
        **kwargs,
    )
    db.add(subject)
    db.flush()
    return subject


def _session(db, user=None, subject=None, **kwargs):
    user = user or _user(db)
    subject = subject or _subject(db)
    session = LearningSession(
        user_id=kwargs.pop("user_id", user.id),
        subject_id=kwargs.pop("subject_id", subject.id),
        **kwargs,
    )
    db.add(session)
    db.flush()
    return session


def _message(db, session=None, **kwargs):
    session = session or _session(db)
    message = Message(
        session_id=kwargs.pop("session_id", session.id),
        sender=kwargs.pop("sender", "student"),
        content=kwargs.pop("content", "A valid answer."),
        message_type=kwargs.pop("message_type", "question"),
        **kwargs,
    )
    db.add(message)
    db.flush()
    return message


# ---------------------------------------------------------------------------
# users
# ---------------------------------------------------------------------------
def test_email_must_be_lowercase(db):
    db.add(User(name="A", email="A@B.CO", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_role_check(db):
    db.add(User(name="A", email="a@b.co", password_hash="x", role="teacher"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_email_is_unique(db):
    _user(db, email="unique@example.com")
    db.add(User(name="B", email="unique@example.com", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_user_required_columns_are_not_null(db):
    db.add(User(name=None, email="null-name@example.com", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.flush()


# ---------------------------------------------------------------------------
# learner_profiles
# ---------------------------------------------------------------------------
def test_profile_level_check(db):
    user = _user(db)
    db.add(LearnerProfile(user_id=user.id, current_level="expert"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_profile_level_score_range(db):
    user = _user(db)
    db.add(LearnerProfile(user_id=user.id, level_score=1.5))
    with pytest.raises(IntegrityError):
        db.flush()


def test_profile_counts_are_nonnegative(db):
    user = _user(db)
    db.add(LearnerProfile(user_id=user.id, assessment_count=-1))
    with pytest.raises(IntegrityError):
        db.flush()


def test_profile_user_id_is_unique(db):
    user = _user(db)
    db.add(LearnerProfile(user_id=user.id))
    db.flush()
    db.add(LearnerProfile(user_id=user.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_profile_required_columns_are_not_null(db):
    db.add(LearnerProfile(user_id=None))
    with pytest.raises(IntegrityError):
        db.flush()


# ---------------------------------------------------------------------------
# subjects
# ---------------------------------------------------------------------------
def test_default_subject_names_are_case_insensitively_unique(db):
    _subject(db, name="Unique Default", owner_id=None)
    db.add(Subject(name="unique default", description="d", owner_id=None))
    with pytest.raises(IntegrityError):
        db.flush()


def test_owner_subject_names_are_case_insensitively_unique(db):
    owner = _user(db)
    _subject(db, name="Owned Subject", owner_id=owner.id)
    db.add(Subject(name="OWNED SUBJECT", description="d", owner_id=owner.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_subject_name_is_not_null(db):
    db.add(Subject(name=None, description="d"))
    with pytest.raises(IntegrityError):
        db.flush()


# ---------------------------------------------------------------------------
# learning_sessions
# ---------------------------------------------------------------------------
def test_session_status_check(db):
    with pytest.raises(IntegrityError):
        _session(db, status="paused")


def test_active_session_cannot_have_an_end_time(db):
    with pytest.raises(IntegrityError):
        _session(db, status="active", ended_at=datetime.now(UTC))


def test_finished_session_requires_an_end_time(db):
    with pytest.raises(IntegrityError):
        _session(db, status="completed", ended_at=None)


def test_session_must_end_after_it_starts(db):
    start = datetime.now(UTC)
    with pytest.raises(IntegrityError):
        _session(
            db,
            status="completed",
            started_at=start,
            ended_at=start - timedelta(seconds=1),
        )


def test_session_subject_is_not_null(db):
    user = _user(db)
    with pytest.raises(IntegrityError):
        _session(db, user=user, subject_id=None)


# ---------------------------------------------------------------------------
# messages
# ---------------------------------------------------------------------------
def test_message_sender_check(db):
    with pytest.raises(IntegrityError):
        _message(db, sender="teacher")


def test_message_type_check(db):
    with pytest.raises(IntegrityError):
        _message(db, message_type="answer")


def test_message_content_not_empty(db):
    with pytest.raises(IntegrityError):
        _message(db, content="")


def test_message_sender_and_type_must_be_consistent(db):
    with pytest.raises(IntegrityError):
        _message(db, sender="agent", message_type="response")


def test_message_content_is_not_null(db):
    with pytest.raises(IntegrityError):
        _message(db, content=None)


# ---------------------------------------------------------------------------
# learner_assessments
# ---------------------------------------------------------------------------
def _assessment(db, message=None, **kwargs):
    message = message or _message(db)
    assessment = LearnerAssessment(
        session_id=kwargs.pop("session_id", message.session_id),
        message_id=kwargs.pop("message_id", message.id),
        correctness_score=kwargs.pop("correctness_score", 0.5),
        reasoning_score=kwargs.pop("reasoning_score", 0.5),
        confidence_score=kwargs.pop("confidence_score", 0.5),
        difficulty_level=kwargs.pop("difficulty_level", 2),
        **kwargs,
    )
    db.add(assessment)
    db.flush()
    return assessment


def test_assessment_correctness_range(db):
    with pytest.raises(IntegrityError):
        _assessment(db, correctness_score=1.5)


def test_assessment_reasoning_range(db):
    with pytest.raises(IntegrityError):
        _assessment(db, reasoning_score=-0.1)


def test_assessment_confidence_range(db):
    with pytest.raises(IntegrityError):
        _assessment(db, confidence_score=1.01)


def test_assessment_difficulty_range(db):
    with pytest.raises(IntegrityError):
        _assessment(db, difficulty_level=6)


def test_assessment_message_is_unique(db):
    message = _message(db)
    _assessment(db, message=message)
    db.add(
        LearnerAssessment(
            session_id=message.session_id,
            message_id=message.id,
            correctness_score=0.2,
            reasoning_score=0.2,
            confidence_score=0.2,
            difficulty_level=2,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


# ---------------------------------------------------------------------------
# learning_progress
# ---------------------------------------------------------------------------
def test_progress_user_and_subject_are_unique(db):
    user = _user(db)
    subject = _subject(db)
    db.add(LearningProgress(user_id=user.id, subject_id=subject.id))
    db.flush()
    db.add(LearningProgress(user_id=user.id, subject_id=subject.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_progress_mastery_range(db):
    user = _user(db)
    subject = _subject(db)
    db.add(LearningProgress(user_id=user.id, subject_id=subject.id, mastery_score=2))
    with pytest.raises(IntegrityError):
        db.flush()


def test_progress_topics_must_be_consistent(db):
    user = _user(db)
    subject = _subject(db)
    db.add(
        LearningProgress(
            user_id=user.id, subject_id=subject.id, topics_attempted=1, topics_mastered=2
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


# ---------------------------------------------------------------------------
# knowledge_documents and document_chunks
# ---------------------------------------------------------------------------
def _document(db, **kwargs):
    subject = kwargs.pop("subject", None) or _subject(db)
    document = KnowledgeDocument(
        subject_id=kwargs.pop("subject_id", subject.id),
        title=kwargs.pop("title", "Notes"),
        file_name=kwargs.pop("file_name", "notes.txt"),
        content_hash=kwargs.pop("content_hash", uuid.uuid4().hex * 2),
        **kwargs,
    )
    db.add(document)
    db.flush()
    return document


def test_document_status_check(db):
    with pytest.raises(IntegrityError):
        _document(db, status="ready")


def test_document_is_unique_per_subject_and_hash(db):
    subject = _subject(db)
    digest = "a" * 64
    _document(db, subject=subject, content_hash=digest)
    db.add(
        KnowledgeDocument(
            subject_id=subject.id,
            title="Duplicate",
            file_name="duplicate.txt",
            content_hash=digest,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_document_required_columns_are_not_null(db):
    with pytest.raises(IntegrityError):
        _document(db, content_hash=None)


def test_chunk_index_is_nonnegative(db):
    document = _document(db)
    db.add(DocumentChunk(document_id=document.id, content="x", chunk_index=-1))
    with pytest.raises(IntegrityError):
        db.flush()


def test_chunk_is_unique_per_document_and_index(db):
    document = _document(db)
    db.add(DocumentChunk(document_id=document.id, content="one", chunk_index=0))
    db.flush()
    db.add(DocumentChunk(document_id=document.id, content="two", chunk_index=0))
    with pytest.raises(IntegrityError):
        db.flush()


def test_chunk_vector_id_is_unique(db):
    from sqlalchemy import text

    document = _document(db)
    first = DocumentChunk(document_id=document.id, content="one", chunk_index=0)
    db.add(first)
    db.flush()
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO document_chunks "
                "(id, document_id, content, chunk_index, vector_id, created_at) "
                "OVERRIDING SYSTEM VALUE "
                "VALUES (:id, :document_id, 'two', 1, :vector_id, now())"
            ),
            {
                "id": uuid.uuid4(),
                "document_id": document.id,
                "vector_id": first.vector_id,
            },
        )


def test_chunk_required_columns_are_not_null(db):
    document = _document(db)
    db.add(DocumentChunk(document_id=document.id, content=None, chunk_index=0))
    with pytest.raises(IntegrityError):
        db.flush()
