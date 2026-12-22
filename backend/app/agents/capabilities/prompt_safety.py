"""Utilities for keeping untrusted text inside its prompt data blocks."""

from __future__ import annotations

import re

_DATA_BLOCK_NAMES = (
    "assessment_data",
    "conversation_message",
    "core_question",
    "document_chunks",
    "last_agent_question",
    "learner_preferences",
    "memory_summary",
    "recent_conversation",
    "reference_final_answer",
    "reference_material",
    "recurring_misconceptions",
    "session_conversation",
    "student_message",
    "subject_context",
    "subject_description",
    "subject_name",
    "topic_name",
    "target_concepts",
    "tutor_reply",
)

_DATA_TAG = re.compile(
    rf"</?(?:{'|'.join(_DATA_BLOCK_NAMES)})(?=[\s>/])",
    flags=re.IGNORECASE,
)


def neutralize_untrusted_delimiters(text: str) -> str:
    """Escape prompt data-block tags, including case and attribute variants."""
    return _DATA_TAG.sub(lambda match: "&lt;" + match.group(0)[1:], str(text))
