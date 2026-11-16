"""Progress service -- Phase 6 (FR-PRG-*).

Pure helpers (session_score, update_mastery, merge_strengths, merge_weaknesses)
follow §15.5 / §15.6 exactly and contain no database code so they are easy to test.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.ids import require_uuid
from app.models import LearnerProfile, LearningProgress, LearningSession, Subject

# ---------------------------------------------------------------------------
# Pure helpers (§15.6 mastery)
# ---------------------------------------------------------------------------

def session_score(perf_history: list[float], hints_used: int) -> float:
    """Session score from the last 3 performance values minus hint penalty.

    base = mean(last 3 values of perf_history)
    session_score = max(0, base − 0.05 · min(hints_used, 4))
    """
    values = [float(v) for v in (perf_history or []) if v is not None]
    if not values:
        return 0.0
    base = sum(values[-3:]) / min(3, len(values))
    penalty = 0.05 * min(hints_used, 4)
    return max(0.0, base - penalty)


def update_mastery(old: float, score: float, is_first: bool) -> float:
    """EMA mastery update.

    First completed session sets mastery directly; later sessions use
    0.70 · old + 0.30 · score.
    """
    if is_first:
        return max(0.0, min(1.0, score))
    return max(0.0, min(1.0, 0.70 * old + 0.30 * score))


# ---------------------------------------------------------------------------
# Pure helpers (§15.5 strengths and weaknesses)
# ---------------------------------------------------------------------------

def _merge_items(
    existing: list[dict[str, Any]],
    new_names: list[str],
    now: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Merge new names into an existing list of {name, count, last_seen_at}.

    Increments count for existing names, adds new ones with count 1, refreshes
    last_seen_at, then keeps the top ``limit`` by (count desc, last_seen_at
    desc) -- oldest and lowest count leave first.
    """
    items: dict[str, dict[str, Any]] = {}
    for entry in existing or []:
        name = entry.get("name")
        if name is None:
            continue
        items[name] = {
            "name": name,
            "count": int(entry.get("count", 1)),
            "last_seen_at": entry.get("last_seen_at", now),
        }

    for raw_name in dict.fromkeys(new_names or []):
        name = raw_name.strip() if isinstance(raw_name, str) else raw_name
        if not name:
            continue
        if name in items:
            items[name]["count"] += 1
        else:
            items[name] = {"name": name, "count": 1, "last_seen_at": now}
        items[name]["last_seen_at"] = now

    ordered = sorted(
        items.values(),
        key=lambda e: (e["count"], e["last_seen_at"]),
        reverse=True,
    )
    return ordered[:limit]


def merge_strengths(
    existing: list[dict[str, Any]], new_concepts: list[str], now: str | None = None
) -> list[dict[str, Any]]:
    """Merge demonstrated concepts into the strengths list (max 10)."""
    stamp = now or datetime.now(UTC).isoformat()
    return _merge_items(existing, new_concepts, stamp)


def merge_weaknesses(
    existing: list[dict[str, Any]], new_labels: list[str], now: str | None = None
) -> list[dict[str, Any]]:
    """Merge misconception labels into the weaknesses list (max 10)."""
    stamp = now or datetime.now(UTC).isoformat()
    return _merge_items(existing, new_labels, stamp)


# ---------------------------------------------------------------------------
# Service methods
# ---------------------------------------------------------------------------

class ProgressService:
    def __init__(self, db: Session):
        self.db = db

    # -- apply_session_result -------------------------------------------

    def apply_session_result(
        self,
        user_id: UUID,
        subject_id: UUID,
        session_score: float,
        completed: bool,
        session_id: UUID | None = None,
    ) -> None:
        """Update learning_progress for one session end (§15.6)."""
        user_id = require_uuid(user_id, label="user_id")
        subject_id = require_uuid(subject_id, label="subject_id")

        progress = self.db.scalar(
            select(LearningProgress).where(
                LearningProgress.user_id == user_id,
                LearningProgress.subject_id == subject_id,
            ).with_for_update()
        )
        if progress is None:
            return

        if completed:
            prior_completed_query = select(func.count()).select_from(LearningSession).where(
                    LearningSession.user_id == user_id,
                    LearningSession.subject_id == subject_id,
                    LearningSession.status == "completed",
                )
            if session_id is not None:
                prior_completed_query = prior_completed_query.where(
                    LearningSession.id != require_uuid(session_id, label="session_id")
                )
            prior_completed = self.db.scalar(prior_completed_query)
            is_first = (prior_completed or 0) == 0

            new_mastery = update_mastery(
                float(progress.mastery_score or 0.0), session_score, is_first
            )
            progress.mastery_score = new_mastery
            if session_score >= 0.75:
                progress.topics_mastered = min(
                    int(progress.topics_attempted or 0),
                    int(progress.topics_mastered or 0) + 1,
                )
        progress.last_activity_at = func.now()

        self.db.flush()

    # -- overview ---------------------------------------------------------

    def overview(self, user):
        """Level, level score, total sessions, strengths/weaknesses, per-subject progress."""
        profile = self.db.scalar(
            select(LearnerProfile).where(LearnerProfile.user_id == user.id)
        )
        if profile is None:
            return {
                "current_level": "beginner",
                "level_score": 0.0,
                "total_sessions": 0,
                "strengths": [],
                "weaknesses": [],
                "subjects": [],
            }

        strengths = profile.strengths or []
        weaknesses = profile.weaknesses or []

        progress_by_subject = {
            row.subject_id: row
            for row in self.db.scalars(
                select(LearningProgress).where(LearningProgress.user_id == user.id)
            )
        }
        subjects = []
        for subject in self.db.scalars(
            select(Subject)
            .where(Subject.visible_to(user.id))
            .order_by(Subject.name.asc(), Subject.id.asc())
        ):
            row = progress_by_subject.get(subject.id)
            subjects.append(
                {
                    "subject_id": subject.id,
                    "subject_name": subject.name,
                    "mastery_score": float(row.mastery_score or 0.0) if row else 0.0,
                    "topics_attempted": int(row.topics_attempted or 0) if row else 0,
                    "topics_mastered": int(row.topics_mastered or 0) if row else 0,
                    "last_activity_at": row.last_activity_at if row else None,
                    "recent_scores": [],
                }
            )

        return {
            "current_level": profile.current_level,
            "level_score": float(profile.level_score or 0.0),
            "total_sessions": int(profile.total_sessions or 0),
            "strengths": strengths,
            "weaknesses": weaknesses,
            "subjects": subjects,
        }

    # -- for_subject ------------------------------------------------------

    def for_subject(self, user, subject_id: UUID):
        """Progress for one subject plus a trend from the last 10 completed sessions."""
        subject_id = require_uuid(subject_id, label="subject_id")

        subject = self.db.scalar(
            select(Subject).where(
                Subject.id == subject_id, Subject.visible_to(user.id)
            )
        )
        if subject is None:
            raise NotFoundError("Subject not found.")

        progress = self.db.scalar(
            select(LearningProgress).where(
                LearningProgress.user_id == user.id,
                LearningProgress.subject_id == subject_id,
            )
        )

        sessions = list(
            self.db.scalars(
                select(LearningSession)
                .where(
                    LearningSession.user_id == user.id,
                    LearningSession.subject_id == subject_id,
                    LearningSession.status == "completed",
                )
                .order_by(LearningSession.ended_at.desc())
                .limit(10)
            )
        )

        recent_scores = []
        for session in sessions:
            state = session.agent_state or {}
            perf_history = state.get("perf_history", []) or []
            hints_used = state.get("hints_used", 0) or 0
            recent_scores.append(session_score(perf_history, hints_used))
        recent_scores.reverse()

        if progress is None:
            return {
                "subject_id": subject_id,
                "subject_name": subject.name,
                "mastery_score": 0.0,
                "topics_attempted": 0,
                "topics_mastered": 0,
                "last_activity_at": None,
                "recent_scores": recent_scores,
            }

        return {
            "subject_id": progress.subject_id,
            "subject_name": subject.name,
            "mastery_score": float(progress.mastery_score or 0.0),
            "topics_attempted": int(progress.topics_attempted or 0),
            "topics_mastered": int(progress.topics_mastered or 0),
            "last_activity_at": progress.last_activity_at,
            "recent_scores": recent_scores,
        }
