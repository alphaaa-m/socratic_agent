"""Summary prompt for ending a tutoring session (docs Sec 16.6.1)."""

SUMMARY_PROMPT = """Summarize the tutoring session for the student. Use simple words.
Input: core question, conversation, assessments (scores and misconceptions), and
the final outcome ({outcome}).

CORE QUESTION:
{core_question}

CONVERSATION:
{conversation}

ASSESSMENTS (scores and misconceptions):
{assessments}

Return a structured SessionSummary as JSON with these fields:
- outcome: one of {{resolved, partial, unresolved}}
- overview: exactly 3 sentences
- key_concepts: list of short concept names
- strengths: list of what the student did well
- misconceptions_addressed: list of misconception labels
- areas_to_review: list of topics to revisit
- next_steps: no more than 3 concrete actions

The provided outcome is authoritative; return it unchanged. If the outcome is
not "resolved", do not state or imply the final answer to the core question.
Do not infer a correct final answer from the conversation. Summarize only what
the stored conversation and assessments support.
"""
