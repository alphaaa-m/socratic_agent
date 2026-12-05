"""A real two-connection race produces exactly one TURN_CONFLICT (Sec 24.4)."""

import threading
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.schemas import (
    AgentTurnOutput,
    EvaluationResult,
    LearnerUpdate,
    TutorReply,
)
from app.core.exceptions import TurnConflictError
from app.models import LearnerProfile, LearningSession, Message, Subject, User
from app.services.tutoring_service import TutoringService


class BarrierAgent:
    """Pause both turns until each has read the same turn_index, then write."""

    def __init__(self, barrier):
        self.barrier = barrier
        self.retriever = None

    def handle_turn(self, turn):
        self.barrier.wait(timeout=10)
        return AgentTurnOutput(
            reply=TutorReply(message="What is your next step?", message_type="guidance"),
            evaluation=EvaluationResult(
                correctness_score=0.5,
                reasoning_score=0.5,
                confidence_score=0.5,
                feedback="Keep going.",
                addresses_core_question=False,
            ),
            performance=0.5,
            difficulty_used=turn.state.difficulty,
            new_state=turn.state.model_copy(update={"turn_index": turn.state.turn_index + 1}),
            learner_update=LearnerUpdate(
                level_score=turn.profile.level_score,
                assessment_count=turn.profile.assessment_count + 1,
                current_level=turn.profile.current_level,
            ),
            retrieved=[],
            rag_status="off",
        )


def test_two_writes_with_the_same_turn_index_produce_one_turn_conflict(engine):
    email = f"turn-race-{uuid.uuid4().hex}@example.com"
    setup = Session(engine)
    try:
        user = User(name="Race User", email=email, password_hash="x")
        subject = Subject(name=f"Race subject {uuid.uuid4().hex}", description="d")
        setup.add_all([user, subject])
        setup.flush()
        setup.add(LearnerProfile(user_id=user.id))
        session = LearningSession(user_id=user.id, subject_id=subject.id, status="active")
        setup.add(session)
        setup.commit()
        user_id, session_id, subject_id = user.id, session.id, subject.id
    finally:
        setup.close()

    barrier = threading.Barrier(2)
    results: list[BaseException | None] = [None, None]

    def run(index: int) -> None:
        db = Session(engine)
        try:
            user = db.get(User, user_id)
            TutoringService(db, BarrierAgent(barrier)).handle_student_message(
                user, session_id, "My answer"
            )
        except BaseException as exc:  # noqa: BLE001 -- asserted below
            results[index] = exc
        finally:
            db.close()

    threads = [threading.Thread(target=run, args=(index,)) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert all(not thread.is_alive() for thread in threads)
    successes = [result for result in results if result is None]
    conflicts = [result for result in results if isinstance(result, TurnConflictError)]
    assert len(successes) == 1, results
    assert len(conflicts) == 1, results

    check = Session(engine)
    try:
        assert check.scalar(
            select(func.count()).select_from(Message).where(Message.session_id == session_id)
        ) == 2
        assert check.get(LearningSession, session_id).agent_state["turn_index"] == 1
    finally:
        # Remove the race data; the test database is shared with the other tests.
        session_row = check.get(LearningSession, session_id)
        if session_row is not None:
            check.delete(session_row)
            check.flush()
        user = check.get(User, user_id)
        if user is not None:
            check.delete(user)
            check.flush()
        subject = check.get(Subject, subject_id)
        if subject is not None:
            check.delete(subject)
        check.commit()
        check.close()
