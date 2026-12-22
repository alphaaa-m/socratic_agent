"""Integration tests for Phase 6 end session + summary + mastery (FR-SUM-*)."""


import pytest
from sqlalchemy import func, select

from app.agents.schemas import EvaluationResult
from app.models import (
    LearningProgress,
    LearningSession,
    Message,
    Subject,
)
from app.services.progress_service import session_score
from tests.phase_1.conftest import register
from tests.phase_2.conftest import authorization_for
from tests.topic_helpers import make_indexed_topic

pytestmark = pytest.mark.phase6


def make_subject(db, name="Phase 6 subject"):
    subject = Subject(name=name, description="Tests")
    db.add(subject)
    db.flush()
    return subject


def result(c, r, k, feedback, *, addresses=False, misconception=None, hint=False, concepts=None):
    return EvaluationResult(
        correctness_score=c,
        reasoning_score=r,
        confidence_score=k,
        feedback=feedback,
        addresses_core_question=addresses,
        misconception=misconception,
        requests_hint=hint,
        demonstrated_concepts=concepts or [],
    )


def create_session(client, db, email):
    user_data = register(client, email=email)
    subject = make_subject(db)
    topic = make_indexed_topic(db, subject)
    headers = authorization_for(client, email)
    response = client.post(
        "/api/v1/sessions", headers=headers, json={"subject_id": str(subject.id), "topic_id": str(topic.id)}
    )
    assert response.status_code == 201, response.text
    return user_data, headers, response.json()["id"], subject.id


def test_end_resolved_session_sets_completed_and_summary(client, db, fake_gateway):
    _, headers, session_id, _subject_id = create_session(
        client, db, "end-resolved@example.com"
    )
    # Put the session in a resolved state directly.
    session = db.get(LearningSession, session_id)
    session.agent_state = {
        "difficulty": 2,
        "hint_level": 0,
        "hints_used": 1,
        "resolved": True,
        "core_question": "Why does 0.1 + 0.2 == 0.3 return False in Python?",
        "perf_history": [0.355, 0.855, 0.9275],
        "demonstrated_concepts": ["binary fractions"],
        "misconceptions": {"x": 1},
        "turn_index": 3,
    }
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.add(Message(session_id=session_id, sender="agent", content="a", message_type="guidance"))
    db.commit()

    # Make the fake gateway return a resolved summary.
    from app.agents.schemas import SessionSummary

    fake_gateway.summarize_session = lambda messages: SessionSummary(
        outcome="resolved",
        overview="You reached the answer.",
        key_concepts=["binary fractions"],
        strengths=["You kept going."],
        misconceptions_addressed=[],
        areas_to_review=[],
        next_steps=["Try a similar problem."],
        generated_by="llm",
    )

    response = client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["ended_at"] is not None
    assert body["summary"] is not None
    assert body["summary"]["outcome"] == "resolved"

    session = db.get(LearningSession, session_id)
    assert session.status == "completed"
    assert session.ended_at is not None
    assert session.summary["outcome"] == "resolved"

    summary_messages = list(
        db.scalars(
            select(Message).where(
                Message.session_id == session_id, Message.message_type == "summary"
            )
        )
    )
    assert len(summary_messages) == 1
    assert summary_messages[0].sender == "agent"


def test_end_abandoned_session_does_not_change_mastery(client, db, fake_gateway):
    _, headers, session_id, subject_id = create_session(
        client, db, "end-abandoned@example.com"
    )
    session = db.get(LearningSession, session_id)
    session.agent_state = {
        "difficulty": 2,
        "hint_level": 0,
        "hints_used": 0,
        "resolved": False,
        "core_question": "Why?",
        "perf_history": [0.3, 0.2, 0.3],
        "demonstrated_concepts": [],
        "misconceptions": {},
        "turn_index": 2,
    }
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.add(Message(session_id=session_id, sender="agent", content="a", message_type="guidance"))
    db.commit()

    before = db.get(LearningSession, session_id)
    progress_before = db.scalar(
        select(LearningProgress).where(
            LearningProgress.user_id == before.user_id,
            LearningProgress.subject_id == subject_id,
        )
    )
    mastery_before = progress_before.mastery_score

    response = client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "abandoned"

    progress_after = db.scalar(
        select(LearningProgress).where(
            LearningProgress.user_id == before.user_id,
            LearningProgress.subject_id == subject_id,
        )
    )
    assert progress_after.mastery_score == mastery_before
    assert progress_after.last_activity_at is not None


def test_second_end_request_returns_409(client, db, fake_gateway):
    _, headers, session_id, _ = create_session(client, db, "end-twice@example.com")
    session = db.get(LearningSession, session_id)
    session.agent_state = {"difficulty": 2, "resolved": True, "turn_index": 1}
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.add(Message(session_id=session_id, sender="agent", content="a", message_type="guidance"))
    db.commit()

    assert client.post(f"/api/v1/sessions/{session_id}/end", headers=headers).status_code == 200
    assert client.post(f"/api/v1/sessions/{session_id}/end", headers=headers).status_code == 409


def test_summary_gateway_runs_outside_database_transaction(client, db, fake_gateway):
    from app.agents.schemas import SessionSummary

    _, headers, session_id, _ = create_session(client, db, "end-no-transaction@example.com")
    session = db.get(LearningSession, session_id)
    session.agent_state = {"difficulty": 2, "resolved": False, "turn_index": 1}
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.commit()

    def summarize(messages):
        assert not db.in_transaction()
        return SessionSummary(
            outcome="unresolved", overview="Three sentence fallback summary.",
            key_concepts=[], strengths=[], misconceptions_addressed=[],
            areas_to_review=[], next_steps=[], generated_by="llm",
        )

    fake_gateway.summarize_session = summarize
    response = client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
    assert response.status_code == 200, response.text


def test_end_session_write_is_atomic(client, db, fake_gateway, monkeypatch):
    _, headers, session_id, subject_id = create_session(client, db, "end-atomic@example.com")
    session = db.get(LearningSession, session_id)
    session.agent_state = {
        "difficulty": 2,
        "resolved": True,
        "turn_index": 1,
        "perf_history": [0.9],
        "hints_used": 0,
    }
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.commit()

    from app.services.progress_service import ProgressService

    def fail_progress_update(*args, **kwargs):
        raise RuntimeError("simulated progress update failure")

    monkeypatch.setattr(ProgressService, "apply_session_result", fail_progress_update)
    with pytest.raises(RuntimeError, match="simulated progress update failure"):
        client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)

    db.expire_all()
    session = db.get(LearningSession, session_id)
    assert session.status == "active"
    assert session.ended_at is None
    assert session.summary is None
    assert db.scalar(select(func.count()).select_from(Message).where(
        Message.session_id == session.id, Message.message_type == "summary"
    )) == 0
    progress = db.scalar(select(LearningProgress).where(
        LearningProgress.user_id == session.user_id,
        LearningProgress.subject_id == subject_id,
    ))
    assert progress.mastery_score == 0
    assert progress.topics_mastered == 0


def test_llm_failure_still_ends_session_with_fallback(client, db, fake_gateway):
    _, headers, session_id, _subject_id = create_session(
        client, db, "end-llmfail@example.com"
    )
    session = db.get(LearningSession, session_id)
    session.agent_state = {"difficulty": 2, "resolved": True, "turn_index": 1}
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.add(Message(session_id=session_id, sender="agent", content="a", message_type="guidance"))
    db.commit()

    fake_gateway.fail_next("summarize_session")

    response = client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["summary"] is not None
    assert body["summary"]["generated_by"] == "fallback"

    session = db.get(LearningSession, session_id)
    assert session.status == "completed"
    assert session.summary["generated_by"] == "fallback"


def test_ownership_another_student_gets_404(client, db, fake_gateway):
    _, _headers, session_id, _ = create_session(client, db, "end-owner@example.com")
    stranger = register(client, email="end-stranger@example.com")
    foreign_headers = authorization_for(client, stranger["email"])
    assert client.post(f"/api/v1/sessions/{session_id}/end", headers=foreign_headers).status_code == 404
    assert client.get(f"/api/v1/sessions/{session_id}/summary", headers=foreign_headers).status_code == 404


def test_summary_endpoint_404_without_summary(client, db, fake_gateway):
    _, headers, session_id, _ = create_session(client, db, "end-nosummary@example.com")
    assert client.get(f"/api/v1/sessions/{session_id}/summary", headers=headers).status_code == 404


def test_summary_endpoint_returns_saved_summary(client, db, fake_gateway):
    """Sec 18.6: SessionSummaryResponse carries session_id, status and summary."""
    _, headers, session_id, _ = create_session(client, db, "end-hassummary@example.com")
    ended = client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
    assert ended.status_code == 200, ended.text

    response = client.get(f"/api/v1/sessions/{session_id}/summary", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["session_id"] == session_id
    assert body["status"] == ended.json()["status"]
    assert body["summary"] == ended.json()["summary"]


def test_section_23_example_values(client, db, fake_gateway):
    """§23: session score 0.6625, mastery 0.663, topics_attempted 1, topics_mastered 0."""
    _, headers, session_id, subject_id = create_session(
        client, db, "end-section23@example.com"
    )
    client.post(
        f"/api/v1/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "Why does 0.1 + 0.2 == 0.3 return False in Python?"},
    )
    fake_gateway.eval_queue.extend(
        [
            result(.4, .3, .4, "Good try.", misconception=" Treats a rounded decimal as an exact value! ", hint=True),
            result(.9, .8, .8, "You identified a useful base 10 pattern."),
            result(.95, .9, .9, "You connected the idea to binary storage.", addresses=True, concepts=["finite and repeating expansions"]),
        ]
    )
    for i in range(3):
        client.post(
            f"/api/v1/sessions/{session_id}/messages",
            headers=headers,
            json={"content": f"answer {i}"},
        )

    session = db.get(LearningSession, session_id)
    session.agent_state = {
        "difficulty": 2,
        "hint_level": 1,
        "hints_used": 1,
        "resolved": True,
        "core_question": "Why does 0.1 + 0.2 == 0.3 return False in Python?",
        "perf_history": [0.355, 0.855, 0.9275],
        "demonstrated_concepts": ["finite and repeating expansions"],
        "misconceptions": {"treats a rounded decimal as an exact value": 1},
        "turn_index": 3,
    }
    db.add(Message(session_id=session_id, sender="student", content="q", message_type="question"))
    db.add(Message(session_id=session_id, sender="agent", content="a", message_type="guidance"))
    db.commit()

    state = session.agent_state
    assert state["perf_history"][-1] == 0.9275

    score = session_score(state["perf_history"], state["hints_used"])
    assert score == 0.6625

    response = client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
    assert response.status_code == 200, response.text

    progress = db.scalar(
        select(LearningProgress).where(
            LearningProgress.user_id == session.user_id,
            LearningProgress.subject_id == subject_id,
        )
    )
    # First completed session: mastery = session score, rounded to 3 decimals.
    assert round(float(progress.mastery_score), 3) == 0.663
    assert progress.topics_attempted == 1
    assert progress.topics_mastered == 0  # 0.6625 < 0.75
