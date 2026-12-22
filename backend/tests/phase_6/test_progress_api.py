"""Integration tests for Phase 6 progress APIs (FR-PRG-*)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import LearningProgress, LearningSession, Subject
from tests.phase_1.conftest import register
from tests.phase_2.conftest import authorization_for
from tests.topic_helpers import make_indexed_topic

pytestmark = pytest.mark.phase6


def make_subject(db, name="Progress subject"):
    subject = Subject(name=name, description="Tests")
    db.add(subject)
    db.flush()
    return subject


def start_session(client, db, email, subject_id, topic_id):
    headers = authorization_for(client, email)
    response = client.post(
        "/api/v1/sessions", headers=headers, json={"subject_id": str(subject_id), "topic_id": str(topic_id)}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _now():
    return datetime.now(UTC)


def test_progress_overview_returns_subjects(client, db):
    account = register(client, email="overview@example.com")
    subject = make_subject(db)
    topic = make_indexed_topic(db, subject)
    headers = authorization_for(client, account["email"])
    session_id = start_session(client, db, account["email"], subject.id, topic.id)

    session = db.get(LearningSession, session_id)
    session.status = "completed"
    session.ended_at = _now()
    session.agent_state = {
        "perf_history": [0.8, 0.9, 0.85],
        "hints_used": 0,
        "resolved": True,
        "demonstrated_concepts": ["fractions"],
        "misconceptions": {},
    }
    progress = db.scalar(select(LearningProgress).where(
        LearningProgress.user_id == session.user_id,
        LearningProgress.subject_id == subject.id,
    ))
    progress.mastery_score = 0.85
    progress.topics_mastered = 1
    progress.last_activity_at = session.ended_at
    db.commit()

    response = client.get("/api/v1/progress/", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert "current_level" in body
    assert "level_score" in body
    assert "strengths" in body
    assert "weaknesses" in body
    subject_progress = next(item for item in body["subjects"] if item["subject_id"] == str(subject.id))
    assert subject_progress["mastery_score"] == 0.85
    assert subject_progress["topics_attempted"] == 1
    assert body["total_sessions"] == 1


def test_progress_for_subject_returns_trend(client, db):
    account = register(client, email="trend@example.com")
    subject = make_subject(db)
    topic = make_indexed_topic(db, subject)
    headers = authorization_for(client, account["email"])
    session_id = start_session(client, db, account["email"], subject.id, topic.id)

    session = db.get(LearningSession, session_id)
    session.status = "completed"
    session.ended_at = _now()
    session.agent_state = {
        "perf_history": [0.5, 0.7, 0.9],
        "hints_used": 1,
    }
    progress = db.scalar(select(LearningProgress).where(
        LearningProgress.user_id == session.user_id,
        LearningProgress.subject_id == subject.id,
    ))
    progress.mastery_score = 0.6
    progress.last_activity_at = session.ended_at
    base_time = session.started_at
    for index in range(11):
        db.add(LearningSession(
            user_id=session.user_id,
            subject_id=subject.id,
            status="completed",
            ended_at=base_time + timedelta(seconds=index + 2),
            agent_state={"perf_history": [0.4 + index / 100], "hints_used": 0},
        ))
    db.commit()

    response = client.get(f"/api/v1/progress/{subject.id}", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["subject_id"] == str(subject.id)
    assert body["mastery_score"] == 0.6
    assert len(body["recent_scores"]) == 10
    # The oldest 2 of 12 completed sessions are excluded; values are charted oldest first.
    assert abs(body["recent_scores"][0] - 0.41) < 1e-9
    assert abs(body["recent_scores"][-1] - 0.50) < 1e-9


def test_progress_for_unknown_subject_404(client, db):
    account = register(client, email="unknown-subj@example.com")
    headers = authorization_for(client, account["email"])
    response = client.get(f"/api/v1/progress/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404


def test_progress_ownership_isolated(client, db):
    account_a = register(client, email="progress-a@example.com")
    account_b = register(client, email="progress-b@example.com")
    subject = make_subject(db)
    subject.owner_id = uuid.UUID(account_a["id"])
    topic = make_indexed_topic(db, subject)
    headers_a = authorization_for(client, account_a["email"])
    headers_b = authorization_for(client, account_b["email"])
    session_id = start_session(client, db, account_a["email"], subject.id, topic.id)

    session = db.get(LearningSession, session_id)
    session.status = "completed"
    session.ended_at = _now()
    session.agent_state = {"perf_history": [0.9], "hints_used": 0}
    progress = db.scalar(select(LearningProgress).where(
        LearningProgress.user_id == session.user_id,
        LearningProgress.subject_id == subject.id,
    ))
    progress.mastery_score = 0.9
    progress.topics_mastered = 1
    progress.last_activity_at = session.ended_at
    db.commit()

    response_a = client.get("/api/v1/progress/", headers=headers_a)
    assert response_a.status_code == 200
    assert any(item["subject_id"] == str(subject.id) for item in response_a.json()["subjects"])

    response_b = client.get("/api/v1/progress/", headers=headers_b)
    assert response_b.status_code == 200
    assert all(item["subject_id"] != str(subject.id) for item in response_b.json()["subjects"])
