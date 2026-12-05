"""Session summary generation -- Phase 6 (docs Sec 16.6.1).

Calls the LLM gateway to build a structured ``SessionSummary``. On *any* gateway
failure a fallback summary is returned, built only from stored data
(``generated_by="fallback"``).
"""

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.capabilities.prompt_safety import neutralize_untrusted_delimiters
from app.agents.prompts import SUMMARY_PROMPT
from app.agents.schemas import SessionSummary


class SessionSummarizer:
    def __init__(self, gateway=None):
        self.gateway = gateway

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def summarize(self, data: dict, outcome: str) -> SessionSummary:
        """Summarize a session.

        ``data`` may contain: ``core_question``, ``conversation`` (list of
        dicts with ``sender``/``content``), ``assessments``,
        ``demonstrated_concepts``, ``misconceptions``, ``hints_used``,
        ``turn_count``.
        """
        try:
            messages = self._summary_messages(data, outcome)
            return self.gateway.summarize_session(messages)
        except Exception:  # noqa: BLE001 -- every gateway failure must fall back.
            return self._fallback(data, outcome)

    # ------------------------------------------------------------------
    # LLM path
    # ------------------------------------------------------------------

    def _summary_messages(self, data: dict, outcome: str):
        conversation = self._format_conversation(data.get("conversation", []))
        assessments = self._format_assessments(data.get("assessments", []))

        return [
            SystemMessage(
                content=SUMMARY_PROMPT.format(
                    core_question=neutralize_untrusted_delimiters(
                        data.get("core_question") or "(not set)"
                    ),
                    conversation=conversation or "(no conversation)",
                    assessments=assessments or "(no assessments)",
                    outcome=outcome,
                )
            ),
            HumanMessage(
                content="Please summarize this tutoring session for the student."
            ),
        ]

    @staticmethod
    def _format_conversation(conversation):
        lines = []
        for message in conversation or []:
            sender = "student" if message.get("sender") == "student" else "tutor"
            content = neutralize_untrusted_delimiters(str(message.get("content", "")))
            lines.append(
                f'<conversation_message role="{sender}">{content}</conversation_message>'
            )
        return "\n".join(lines)

    @staticmethod
    def _format_assessments(assessments):
        lines = []
        for assessment in assessments or []:
            correctness = assessment.get("correctness_score", 0)
            reasoning = assessment.get("reasoning_score", 0)
            score = assessment.get(
                "score", 0.55 * float(correctness) + 0.45 * float(reasoning)
            )
            misconception = assessment.get("misconception")
            concepts = assessment.get("demonstrated_concepts", [])
            parts = [
                f"performance={float(score):.3f}",
                f"correctness={float(correctness):.3f}",
                f"reasoning={float(reasoning):.3f}",
            ]
            if misconception:
                parts.append(
                    "misconception="
                    + neutralize_untrusted_delimiters(str(misconception))
                )
            if concepts:
                safe_concepts = [
                    neutralize_untrusted_delimiters(str(concept)) for concept in concepts
                ]
                parts.append(f"concepts={', '.join(safe_concepts)}")
            lines.append(" - " + "; ".join(parts))
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Fallback (no LLM)
    # ------------------------------------------------------------------

    @staticmethod
    def _fallback(data: dict, outcome: str) -> SessionSummary:
        turns = int(data.get("turn_count", 0) or 0)
        demonstrated = data.get("demonstrated_concepts", []) or []
        misconceptions = data.get("misconceptions", {}) or {}
        hints_used = max(0, int(data.get("hints_used", 0) or 0))

        addressed = list(misconceptions.keys()) if misconceptions else []
        concepts = list(dict.fromkeys(demonstrated))[:5]
        outcome = outcome if outcome in {"resolved", "partial", "unresolved"} else "unresolved"
        concepts_text = ", ".join(concepts) if concepts else "the core question"
        if outcome == "resolved":
            first_sentence = f"The session ended after {turns} turn(s) and was completed with the question resolved."
        elif outcome == "partial":
            first_sentence = f"The session ended after {turns} turn(s) with part of the question still open."
        else:
            first_sentence = f"The session ended after {turns} turn(s) without resolving the question."
        overview = (
            f"{first_sentence} You used {hints_used} hint(s) and practiced {concepts_text}. "
            "Review the concepts below, then try a similar problem."
        )
        next_steps = [
            "Review the key concepts from this session.",
            "Try a similar problem on your own.",
            "Ask for a hint if you get stuck.",
        ]

        return SessionSummary(
            outcome=outcome,
            overview=overview,
            key_concepts=concepts,
            strengths=(
                [f"You practiced {concepts[0]}."] if concepts else ["You worked through the session."]
            ),
            misconceptions_addressed=addressed,
            areas_to_review=addressed if addressed else ["The core question of this session."],
            next_steps=next_steps,
            generated_by="fallback",
        )
