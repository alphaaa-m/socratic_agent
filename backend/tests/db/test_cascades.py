"""Cascade deletion tests: removing a user removes all related data."""


from sqlalchemy import func, select

from app.models import (
    LearnerProfile,
    LearningProgress,
    LearningSession,
    Message,
    Subject,
    User,
)


def test_user_deletion_cascades_to_all_related_tables(db):
    user = User(name="Cascade User", email="cascade@example.com", password_hash="x")
    db.add(user)
    db.flush()

    subject = Subject(name="Owned subject", description="d", owner_id=user.id)
    db.add(subject)
    db.flush()

    session = LearningSession(user_id=user.id, subject_id=subject.id, status="active")
    db.add(session)
    db.flush()

    db.add(Message(session_id=session.id, sender="student", content="hi", message_type="question"))
    db.add(LearningProgress(user_id=user.id, subject_id=subject.id, topics_attempted=1))
    db.add(LearnerProfile(user_id=user.id))
    db.commit()

    user_id = user.id
    db.delete(user)
    db.commit()

    assert db.scalar(select(func.count()).select_from(User).where(User.id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearnerProfile).where(LearnerProfile.user_id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearningSession).where(LearningSession.user_id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(LearningProgress).where(LearningProgress.user_id == user_id)) == 0
    assert db.scalar(select(func.count()).select_from(Message).where(Message.session_id.in_(
        select(LearningSession.id).where(LearningSession.user_id == user_id)
    ))) == 0
    assert db.scalar(select(func.count()).select_from(Subject).where(Subject.owner_id == user_id)) == 0