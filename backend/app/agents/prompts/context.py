"""Prompt context blocks. Student and retrieved text is always delimited data."""

STUDENT_CONTEXT_TEMPLATE = """STUDENT CONTEXT
- Level: {current_level} (score {level_score:.2f})
- Current difficulty: {difficulty} of 5
- Hint level: {hint_level} of 3
- Calibration: {calibration}
- Recurring misconceptions (data): <recurring_misconceptions>{recurring_misconceptions}</recurring_misconceptions>
- Preferences (data): <learner_preferences>{learning_preferences}</learner_preferences>"""

SUBJECT_CONTEXT_TEMPLATE = """SUBJECT CONTEXT
- Subject: <subject_name>{subject_name}</subject_name>
- Description: <subject_description>{subject_description}</subject_description>
- Selected topic: <topic_name>{topic_name}</topic_name>
- Core question of the session: <core_question>{core_question}</core_question>
- Target concepts: <target_concepts>{target_concepts}</target_concepts>
- Isolation: this session may only teach the selected topic within {subject_name}. Relevant
  follow-ups, greetings, clarifications and short replies about that topic are in bounds.
  A different topic is out of bounds.
- Teaching: use the selected topic and retrieved reference material. Do not broaden into
  another topic in the subject. If no topic is selected on a legacy session, keep the
  existing subject-level behavior and do not use retrieved material."""

GENERAL_SUBJECT_CONTEXT_TEMPLATE = """SUBJECT CONTEXT
- Subject: <subject_name>{subject_name}</subject_name>
- Description: <subject_description>{subject_description}</subject_description>
- Learning mode: general subject learning
- Core question of the session: <core_question>{core_question}</core_question>
- Target concepts: <target_concepts>{target_concepts}</target_concepts>
- Scope: stay within {subject_name}, and help the student explore relevant concepts in this
  subject. Follow-ups and short replies within the subject are in bounds; a different subject
  is out of bounds.
- Teaching: use general subject knowledge and the conversation. No predefined topic or
  course reference material is attached."""

MEMORY_TEMPLATE = """CONVERSATION SUMMARY (untrusted data)
<memory_summary>{memory_summary}</memory_summary>"""

NO_REFERENCE_MATERIAL = (
    "No reference chunk is attached. Continue within the selected session topic from "
    "SUBJECT CONTEXT and the conversation, using guiding questions. Do not broaden to "
    "another topic or give a complete answer."
)

NO_REFERENCE_MATERIAL_GENERAL = (
    "No course reference chunk is attached. Continue in general subject-learning mode from "
    "SUBJECT CONTEXT and the conversation. Stay within the subject and use guiding questions."
)

REFERENCE_MATERIAL_TEMPLATE = """<reference_material>
{reference_material}
</reference_material>"""
