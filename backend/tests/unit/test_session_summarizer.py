"""Unit tests for Phase 6 session summarizer (fallback on gateway failure)."""

from app.agents.capabilities.session_summarizer import SessionSummarizer
from app.agents.llm_gateway import LLMUnavailableError
from app.agents.schemas import SessionSummary


class FailingGateway:
    def summarize_session(self, messages):
        raise LLMUnavailableError()


class RecordingGateway:
    def __init__(self, result):
        self.calls = 0
        self.result = result

    def summarize_session(self, messages):
        self.calls += 1
        return self.result


def test_fallback_summary_contains_outcome_and_counts():
    summarizer = SessionSummarizer(gateway=FailingGateway())
    data = {
        "core_question": "Why does 0.1 + 0.2 == 0.3 return False?",
        "conversation": [
            {"sender": "student", "content": "Why does 0.1 + 0.2 == 0.3 return False?"},
            {"sender": "agent", "content": "What do you know about binary fractions?"},
        ],
        "demonstrated_concepts": ["binary fractions"],
        "misconceptions": {"treats a rounded decimal as an exact value": 1},
        "hints_used": 1,
        "turn_count": 2,
    }
    summary = summarizer.summarize(data, "unresolved")

    assert isinstance(summary, SessionSummary)
    assert summary.outcome == "unresolved"
    assert summary.generated_by == "fallback"
    assert "abandoned" in summary.overview.lower() or "ended" in summary.overview.lower()
    assert "2" in summary.overview  # turn count mentioned
    assert "binary fractions" in summary.key_concepts


def test_fallback_resolved_mentions_answer():
    summarizer = SessionSummarizer(gateway=FailingGateway())
    summary = summarizer.summarize(
        {"turn_count": 3, "demonstrated_concepts": ["floating-point"]}, "resolved"
    )
    assert summary.outcome == "resolved"
    assert summary.generated_by == "fallback"
    assert "completed" in summary.overview.lower() or "reached" in summary.overview.lower()


def test_summarizer_without_a_gateway_uses_only_stored_data():
    summary = SessionSummarizer().summarize(
        {
            "turn_count": 2,
            "hints_used": 1,
            "demonstrated_concepts": ["binary fractions"],
            "misconceptions": {"rounded decimal treated as exact": 2},
        },
        "partial",
    )
    assert summary.generated_by == "fallback"
    assert summary.outcome == "partial"
    assert "2 turn(s)" in summary.overview
    assert "1 hint(s)" in summary.overview
    assert summary.key_concepts == ["binary fractions"]
    assert len(summary.next_steps) <= 3


def test_summary_prompt_includes_assessments_and_unresolved_answer_rule():
    messages = SessionSummarizer()._summary_messages(
        {
            "core_question": "Why does this expression return false?",
            "assessments": [{
                "correctness_score": 0.4,
                "reasoning_score": 0.6,
                "confidence_score": 0.2,
                "misconception": "treats rounded values as exact",
            }],
        },
        "partial",
    )
    prompt = messages[0].content
    assert "performance=0.490" in prompt
    assert "treats rounded values as exact" in prompt
    assert "do not state or imply the final answer" in prompt
    assert "<session_conversation>" in prompt
    assert "<assessment_data>" in prompt


def test_llm_failure_does_not_prevent_summary():
    """The fallback is returned when the gateway raises; no exception propagates."""
    summarizer = SessionSummarizer(gateway=FailingGateway())
    result = summarizer.summarize({}, "unresolved")
    assert result.outcome == "unresolved"
    assert result.generated_by == "fallback"


def test_llm_success_path_returns_llm_summary():
    expected = SessionSummary(
        outcome="resolved",
        overview="LLM summary.",
        key_concepts=["x"],
        strengths=["y"],
        misconceptions_addressed=[],
        areas_to_review=[],
        next_steps=["z"],
        generated_by="llm",
    )
    summarizer = SessionSummarizer(gateway=RecordingGateway(expected))
    result = summarizer.summarize({}, "resolved")
    assert result is expected
    assert summarizer.gateway.calls == 1
