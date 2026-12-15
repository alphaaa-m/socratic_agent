"""Session service -- Phase 2 (create/list/get), Phase 6 (end) (FR-SES-*, FR-SUM-*)."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.agents.capabilities.level_estimator import START_DIFFICULTY
from app.agents.schemas import AgentState, SessionSummary
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.ids import require_uuid
from app.models import (
    LearnerAssessment,
    LearnerProfile,
    LearningProgress,
    LearningSession,
    Message,
    Subject,
    User,
)
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks
from app.schemas.common import Page


class SessionService:
    def __init__(self, db: Session, agent=None, settings=None):
        self.db = db
        self.agent = agent

    def create(self, user: User, subject_id: UUID, topic_id: UUID | None = None) -> LearningSession:
        """FR-SES-01..03: active session, initial agent_state, counters +1."""
        subject_id = require_uuid(subject_id, label="subject_id")
        if topic_id is not None:
            topic_id = require_uuid(topic_id, label="topic_id")
        try:
            # This lock prevents retirement between the active check and the
            # session creation transaction.
            subject = self.db.scalar(
                select(Subject)
                .where(
                    Subject.id == subject_id,
                    Subject.is_active.is_(True),
                    Subject.visible_to(user.id),
                )
                .with_for_update()
            )
            if subject is None:
                # Do not reveal whether the subject is missing or retired.
                raise NotFoundError("Subject not found.")

            topic_query = (
                select(Topic)
                .join(topic_chunks, topic_chunks.c.topic_id == Topic.id)
                .join(DocumentChunk, DocumentChunk.id == topic_chunks.c.chunk_id)
                .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
                .where(
                    Topic.subject_id == subject.id,
                    KnowledgeDocument.subject_id == subject.id,
                    KnowledgeDocument.status == "indexed",
                )
            )
            if topic_id is None:
                has_available_topics = self.db.scalar(
                    topic_query.with_only_columns(Topic.id).limit(1)
                )
                if has_available_topics is not None:
                    raise BadRequestError(
                        "Select one of the available topics to start a topic-based session."
                    )
                topic = None
            else:
                topic = self.db.scalar(
                    topic_query.where(Topic.id == topic_id).with_for_update(of=Topic)
                )
                if topic is None:
                    raise NotFoundError("Topic not found.")

            profile = self.db.scalar(
                select(LearnerProfile).where(LearnerProfile.user_id == user.id).with_for_update()
            )
            if profile is None:
                raise NotFoundError("Learner profile not found.")

            learning_session = LearningSession(
                user_id=user.id,
                subject_id=subject.id,
                topic_id=topic.id if topic is not None else None,
                status="active",
                ended_at=None,
                agent_state=AgentState(
                    difficulty=START_DIFFICULTY[profile.current_level]
                ).model_dump(),
            )
            self.db.add(learning_session)
            self.db.flush()

            profile_update = self.db.execute(
                update(LearnerProfile)
                .where(LearnerProfile.user_id == user.id)
                .values(total_sessions=LearnerProfile.total_sessions + 1)
            )
            if profile_update.rowcount != 1:
                raise NotFoundError("Learner profile not found.")

            # PostgreSQL handles both the uniqueness race and the increment.
            # There is no Python read-modify-write cycle that could lose an
            # update from a second, concurrent start request.
            self.db.execute(
                insert(LearningProgress)
                .values(user_id=user.id, subject_id=subject.id)
                .on_conflict_do_nothing(index_elements=["user_id", "subject_id"])
            )
            progress_updates = {"last_activity_at": func.now()}
            if topic is not None:
                progress_updates["topics_attempted"] = LearningProgress.topics_attempted + 1
            self.db.execute(
                update(LearningProgress)
                .where(
                    LearningProgress.user_id == user.id,
                    LearningProgress.subject_id == subject.id,
                )
                .values(**progress_updates)
            )
            self.db.commit()
        except Exception:
            # A failed progress operation must undo the session and profile
            # counter changes too.
            self.db.rollback()
            raise

        self.db.refresh(learning_session)
        return learning_session

    def list(self, user: User, subject_id=None, status=None, limit: int = 20, offset: int = 0) -> Page:
        """FR-HIS-01: own sessions newest first."""
        filters = [LearningSession.user_id == user.id]
        if subject_id is not None:
            filters.append(LearningSession.subject_id == require_uuid(subject_id, label="subject_id"))
        if status is not None:
            filters.append(LearningSession.status == status)

        total = self.db.scalar(select(func.count()).select_from(LearningSession).where(*filters)) or 0
        items = list(
            self.db.scalars(
                select(LearningSession)
                .where(*filters)
                .order_by(LearningSession.started_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        return Page(items=items, total=total, limit=limit, offset=offset)

    def get(self, user: User, session_id) -> LearningSession:
        session = self.db.scalar(
            select(LearningSession).where(
                LearningSession.id == require_uuid(session_id, label="session_id"),
                LearningSession.user_id == user.id,
            )
        )
        if session is None:
            # A missing row and another student's row deliberately look alike.
            raise NotFoundError("Session not found.")
        return session

    def end_session(self, user, session_id):
        """FR-SUM-01..04: read → summarize → one write transaction (fallback on failure).

        Only active, owned sessions can end. A second end request returns 409.
        The LLM is called *before* the write transaction; if it fails a fallback
        summary is used and the session still ends.
        """
        session_id = require_uuid(session_id, label="session_id")

        # Read phase. Copy every value needed below before releasing the read
        # transaction, so no database transaction or row lock is held during
        # the potentially slow LLM call.
        session = self.db.scalar(
            select(LearningSession).where(
                LearningSession.id == session_id,
                LearningSession.user_id == user.id,
            )
        )
        if session is None:
            raise NotFoundError("Session not found.")
        if session.status != "active":
            raise ConflictError("The session is not active.")

        state = dict(session.agent_state or {})
        subject_id = session.subject_id
        messages = list(
            self.db.scalars(
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        )
        assessments = list(
            self.db.scalars(
                select(LearnerAssessment)
                .where(LearnerAssessment.session_id == session_id)
                .order_by(LearnerAssessment.created_at.asc(), LearnerAssessment.id.asc())
            )
        )
        conversation = [
            {"sender": item.sender, "content": item.content} for item in messages
        ]
        stored_assessments = [
            {
                "correctness_score": float(item.correctness_score),
                "reasoning_score": float(item.reasoning_score),
                "confidence_score": float(item.confidence_score),
                "misconception": item.misconception,
                "resolves_goal": item.resolves_goal,
            }
            for item in assessments
        ]
        resolved = bool(state.get("resolved", False))
        attempted = bool(state.get("perf_history")) or any(
            item.message_type == "response" for item in messages
        )
        outcome = "resolved" if resolved else "partial" if attempted else "unresolved"
        data = {
            "core_question": state.get("core_question"),
            "conversation": conversation,
            "assessments": stored_assessments,
            "demonstrated_concepts": state.get("demonstrated_concepts", []) or [],
            "concept_history": state.get("concept_history", []) or [],
            "misconceptions": state.get("misconceptions", {}) or {},
            "hints_used": state.get("hints_used", 0) or 0,
            "turn_count": state.get("turn_index") or sum(
                item.sender == "student" for item in messages
            ),
        }
        # End the read transaction before invoking the agent. No session write
        # or row lock can be held while the LLM runs.
        self.db.rollback()

        try:
            if self.agent is None:
                from app.agents.capabilities.session_summarizer import SessionSummarizer

                summary = SessionSummarizer().summarize(data, outcome)
            else:
                summary = self.agent.summarize(data, outcome)
            summary = SessionSummary.model_validate(summary).model_copy(
                update={"outcome": outcome}
            )
        except Exception:  # noqa: BLE001 -- completion must survive any gateway failure.
            # Keep session completion available even if an injected agent or
            # gateway raises outside the normal summarizer error path.
            from app.agents.capabilities.session_summarizer import SessionSummarizer

            summary = SessionSummarizer._fallback(data, outcome)

        # Write phase: one transaction for all persisted session and learner
        # updates. Lock and re-check because a concurrent request may have won
        # while this request was summarizing.
        try:
            session = self.db.scalar(
                select(LearningSession)
                .where(
                    LearningSession.id == session_id,
                    LearningSession.user_id == user.id,
                )
                .with_for_update()
            )
            if session is None:
                raise NotFoundError("Session not found.")
            if session.status != "active":
                raise ConflictError("The session is not active.")

            session.status = "completed" if resolved else "abandoned"
            session.ended_at = datetime.now(UTC)
            session.summary = summary.model_dump()
            self.db.add(
                Message(
                    session_id=session.id,
                    sender="agent",
                    content=summary.overview,
                    message_type="summary",
                )
            )
            self.db.flush()

            from app.services.progress_service import (
                ProgressService,
                merge_strengths,
                merge_weaknesses,
            )
            from app.services.progress_service import (
                session_score as calculate_session_score,
            )

            score = calculate_session_score(
                state.get("perf_history", []) or [], state.get("hints_used", 0) or 0
            )
            ProgressService(self.db).apply_session_result(
                user.id,
                subject_id,
                score,
                completed=resolved,
                session_id=session_id,
            )

            profile = self.db.scalar(
                select(LearnerProfile)
                .where(LearnerProfile.user_id == user.id)
                .with_for_update()
            )
            if profile is None:
                raise NotFoundError("Learner profile not found.")

            now = datetime.now(UTC).isoformat()
            concept_history = state.get("concept_history", []) or []
            high_performance_concepts = [
                concept
                for entry in concept_history
                if float(entry.get("performance", 0.0)) >= 0.85
                for concept in entry.get("concepts", [])
            ]
            profile.strengths = merge_strengths(
                profile.strengths or [], high_performance_concepts, now
            )

            existing_weaknesses = {
                item.get("name") if isinstance(item, dict) else item
                for item in (profile.weaknesses or [])
            }
            misconceptions = state.get("misconceptions", {}) or {}
            to_update = [
                label
                for label, count in misconceptions.items()
                if count >= 2 or label in existing_weaknesses
            ]
            profile.weaknesses = merge_weaknesses(
                profile.weaknesses or [], to_update, now
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        self.db.refresh(session)
        return session

    def get_summary(self, user, session_id):
        """FR-SUM-05: read the saved session summary. 404 if there is none."""
        session_id = require_uuid(session_id, label="session_id")
        session = self.db.scalar(
            select(LearningSession).where(
                LearningSession.id == session_id,
                LearningSession.user_id == user.id,
            )
        )
        if session is None:
            raise NotFoundError("Session not found.")
        if session.summary is None:
            raise NotFoundError("Summary not found.")
        return session
