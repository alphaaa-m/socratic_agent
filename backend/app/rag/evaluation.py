"""Offline evaluation helpers for the retrieval gold set."""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select

from app.models.knowledge_document import KnowledgeDocument
from app.models.subject import Subject

SUBJECT_HINT_ALIASES = {
    "data structures": "DSA",
    "algorithms": "DSA",
    "mathematics": "Basic Mathematics",
    "programming": "Python",
    "ai": "Machine Learning",
}


@dataclass(frozen=True)
class QueryResult:
    query_id: str | int
    query: str
    subject_hint: str
    outcome: Literal["hit", "miss", "skipped"]
    reason: str | None = None
    retrieval_status: str | None = None
    rank: int | None = None

    @property
    def reciprocal_rank(self) -> float:
        """1 / rank of the first correct chunk, or 0 for a miss/skip."""
        return 1.0 / self.rank if self.rank else 0.0


@dataclass(frozen=True)
class EvaluationReport:
    top_k: int
    results: list[QueryResult]

    @property
    def evaluated_count(self) -> int:
        return sum(result.outcome != "skipped" for result in self.results)

    @property
    def hit_count(self) -> int:
        return sum(result.outcome == "hit" for result in self.results)

    @property
    def skipped_count(self) -> int:
        return sum(result.outcome == "skipped" for result in self.results)

    @property
    def hit_percentage(self) -> float | None:
        if not self.evaluated_count:
            return None
        return self.hit_count / self.evaluated_count * 100

    @property
    def mrr(self) -> float | None:
        """Mean reciprocal rank over evaluated (non-skipped) queries."""
        if not self.evaluated_count:
            return None
        total = sum(result.reciprocal_rank for result in self.results)
        return total / self.evaluated_count


def load_catalog(session_factory: Callable[[], Any]) -> tuple[list[Subject], set[str]]:
    """Read active subjects and subjects with indexed documents from the DB."""
    with session_factory() as db:
        subjects = list(
            db.scalars(select(Subject).where(Subject.is_active.is_(True)))
        )
        indexed_subject_ids = {
            str(subject_id)
            for subject_id in db.scalars(
                select(KnowledgeDocument.subject_id)
                .where(KnowledgeDocument.status == "indexed")
                .distinct()
            )
        }
    return subjects, indexed_subject_ids


def _normalized_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _resolve_hint(hint: str, subjects: Iterable[Subject]) -> tuple[Subject | None, str | None]:
    normalized_hint = _normalized_name(hint)
    alias_target = SUBJECT_HINT_ALIASES.get(normalized_hint)
    target_name = alias_target if alias_target is not None else hint
    normalized_target = _normalized_name(target_name)
    matches = [subject for subject in subjects if _normalized_name(subject.name) == normalized_target]

    if not matches:
        if alias_target is not None:
            return None, f"No active subject matches hint '{hint}' (alias target '{alias_target}')."
        return None, f"No active subject matches hint '{hint}'."
    if len(matches) > 1:
        return None, f"Subject hint '{hint}' matches multiple active subjects."
    return matches[0], None


def evaluate_gold_set(
    gold_set: dict[str, Any],
    subjects: Iterable[Subject],
    indexed_subject_ids: set[str],
    retriever_factory: Callable[[], Any],
    top_k: int,
) -> EvaluationReport:
    """Evaluate matching queries with a lazily constructed retrieval pipeline."""
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    active_subjects = [subject for subject in subjects if getattr(subject, "is_active", True)]

    results: list[QueryResult] = []
    retriever = None
    for index, item in enumerate(gold_set["queries"], start=1):
        query_id = item.get("id", index)
        query = item["query"]
        hint = item["subject_hint"]
        subject, reason = _resolve_hint(hint, active_subjects)
        if reason:
            results.append(QueryResult(query_id, query, hint, "skipped", reason))
            continue

        subject_id = str(subject.id)
        if subject_id not in indexed_subject_ids:
            results.append(
                QueryResult(
                    query_id,
                    query,
                    hint,
                    "skipped",
                    f"Subject '{subject.name}' has no indexed documents.",
                )
            )
            continue

        if retriever is None:
            retriever = retriever_factory()
        # Gold retrieval cases predate topic metadata and are explicitly
        # subject-wide evaluation cases. Tutoring always calls retrieve() with
        # a required selected topic.
        retrieve = getattr(retriever, "retrieve_subject", retriever.retrieve)
        chunks, status = retrieve(subject_id, query)
        expected = item["expected_chunk_contains"].casefold()
        rank = next(
            (
                index
                for index, chunk in enumerate(chunks, start=1)
                if expected in chunk.content.casefold()
            ),
            None,
        )
        hit = rank is not None
        results.append(
            QueryResult(
                query_id,
                query,
                hint,
                "hit" if hit else "miss",
                None if hit else f"No retrieved chunk contained '{item['expected_chunk_contains']}'.",
                status,
                rank,
            )
        )

    return EvaluationReport(top_k=top_k, results=results)


def format_report(report: EvaluationReport) -> str:
    """Render concise per-query outcomes and the Hit@K summary."""
    lines = [f"Gold Set Retrieval Evaluation (Hit@{report.top_k})"]
    for result in report.results:
        label = result.outcome.upper()
        line = f"[{result.query_id}] {label} ({result.subject_hint}): {result.query}"
        if result.reason:
            line += f" — {result.reason}"
        elif result.retrieval_status not in (None, "ok"):
            line += f" — retrieval status: {result.retrieval_status}"
        lines.append(line)

    percentage = "n/a" if report.hit_percentage is None else f"{report.hit_percentage:.1f}%"
    mrr = "n/a" if report.mrr is None else f"{report.mrr:.3f}"
    lines.append(
        f"Hit@{report.top_k}: {report.hit_count}/{report.evaluated_count} "
        f"({percentage}); MRR: {mrr}; "
        f"skipped: {report.skipped_count}/{len(report.results)}"
    )
    return "\n".join(lines)
