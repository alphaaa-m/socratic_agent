"""Prompt construction -- Phase 4 (docs Sec 16)."""

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents.capabilities.prompt_safety import neutralize_untrusted_delimiters
from app.agents.prompts import (
    GENERAL_SUBJECT_CONTEXT_TEMPLATE,
    MEMORY_TEMPLATE,
    MODE_INSTRUCTIONS,
    NO_REFERENCE_MATERIAL,
    NO_REFERENCE_MATERIAL_GENERAL,
    OUTPUT_REQUIREMENTS,
    REFERENCE_MATERIAL_TEMPLATE,
    STUDENT_CONTEXT_TEMPLATE,
    SUBJECT_CONTEXT_TEMPLATE,
    SYSTEM_PROMPT,
)

# Calibration thresholds (§15.5)
_CALIBRATION_HIGH_GAP = 0.40
_CALIBRATION_LOW_GAP = -0.40

def _calibration_label(
    confidence: float | None,
    correctness: float | None,
) -> str:
    """Return one of ``overconfident``, ``underconfident`` or ``calibrated``.

    If the values are not yet available (first turn), returns
    ``"not yet assessed"``.
    """
    if confidence is None or correctness is None:
        return "not yet assessed"
    gap = confidence - correctness
    if gap > _CALIBRATION_HIGH_GAP:
        return "overconfident"
    if gap < _CALIBRATION_LOW_GAP:
        return "underconfident"
    return "calibrated"


class PromptBuilder:
    def __init__(self, hints=None):
        self.hints = hints

    def tutor_messages(self, turn, state, learner, chunks, mode, history, evaluation=None):
        """Build the fixed nine-layer prompt without trusting student content."""
        return [
            self._system_layer(),
            self._student_context_layer(turn, state, learner, evaluation),
            self._subject_context_layer(turn, state),
            self._memory_layer(state),
            self._reference_material_layer(chunks, turn),
            self._mode_layer(state, mode),
            *self._history_layer(history),
            self._student_message_layer(turn),
            self._output_layer(),
        ]

    @staticmethod
    def _system_layer() -> SystemMessage:
        return SystemMessage(content=SYSTEM_PROMPT)

    @staticmethod
    def _student_context_layer(turn, state, learner, evaluation=None) -> SystemMessage:
        profile = turn.profile
        preferences = getattr(profile, "learning_preferences", {}) or "none"
        recurring = [
            label for label, count in state.misconceptions.items() if count >= 2
        ]

        calibration = _calibration_label(
            evaluation.confidence_score if evaluation else None,
            evaluation.correctness_score if evaluation else None,
        )

        return SystemMessage(
            content=STUDENT_CONTEXT_TEMPLATE.format(
                current_level=getattr(learner, "current_level", profile.current_level),
                level_score=getattr(learner, "level_score", profile.level_score),
                difficulty=state.difficulty,
                hint_level=state.hint_level,
                calibration=calibration,
                recurring_misconceptions=neutralize_untrusted_delimiters(
                    ", ".join(recurring) or "none"
                ),
                learning_preferences=neutralize_untrusted_delimiters(str(preferences)),
            )
        )

    @staticmethod
    def _subject_context_layer(turn, state) -> SystemMessage:
        topic_name = getattr(turn, "topic_name", None)
        template = SUBJECT_CONTEXT_TEMPLATE if topic_name else GENERAL_SUBJECT_CONTEXT_TEMPLATE
        topic_instructions = (
            "(legacy session without a selected topic)" if topic_name is None else topic_name
        )
        return SystemMessage(
            content=template.format(
                subject_name=neutralize_untrusted_delimiters(turn.subject_name),
                subject_description=neutralize_untrusted_delimiters(
                    turn.subject_description or "(no description provided)"
                ),
                topic_name=neutralize_untrusted_delimiters(topic_instructions),
                core_question=neutralize_untrusted_delimiters(
                    state.core_question or "(not yet set)"
                ),
                target_concepts=neutralize_untrusted_delimiters(
                    ", ".join(state.target_concepts) or "not yet known"
                ),
            )
        )

    @staticmethod
    def _memory_layer(state) -> SystemMessage:
        return SystemMessage(
            content=MEMORY_TEMPLATE.format(
                memory_summary=neutralize_untrusted_delimiters(
                    state.memory_summary or "(no summary yet)"
                )
            )
        )

    @staticmethod
    def _reference_material_layer(chunks, turn) -> SystemMessage:
        references = []
        for index, chunk in enumerate(chunks or [], start=1):
            if isinstance(chunk, dict):
                title = chunk.get("title", "Untitled")
                content = chunk.get("content", "")
            else:
                title = getattr(chunk, "title", "Untitled")
                content = getattr(chunk, "content", "")
            safe_title = neutralize_untrusted_delimiters(str(title))
            safe_content = neutralize_untrusted_delimiters(str(content))
            references.append(f"[{index}] ({safe_title}) {safe_content}")
        if references:
            material = "\n".join(references)
        elif getattr(turn, "topic_name", None):
            material = NO_REFERENCE_MATERIAL
        else:
            material = NO_REFERENCE_MATERIAL_GENERAL
        return SystemMessage(content=REFERENCE_MATERIAL_TEMPLATE.format(reference_material=material))

    def _mode_layer(self, state, mode) -> SystemMessage:
        if mode == "hint":
            instruction = self.hints.instruction(state.hint_level)
        elif mode == "ask":
            instruction = self.hints.instruction(0).format(difficulty=state.difficulty)
        else:
            instruction = MODE_INSTRUCTIONS[mode]
        return SystemMessage(content=f"MODE: {instruction}")

    @staticmethod
    def _student_message_layer(turn) -> HumanMessage:
        student_message = neutralize_untrusted_delimiters(turn.student_message)
        return HumanMessage(content=f"<student_message>{student_message}</student_message>")

    @staticmethod
    def _history_layer(history) -> list:
        """Re-wrap persisted messages so an earlier turn cannot escape its block."""
        result = []
        for message in history[-10:]:
            is_student = isinstance(message, HumanMessage) or getattr(message, "type", None) == "human"
            role = "student" if is_student else "tutor"
            content = neutralize_untrusted_delimiters(str(getattr(message, "content", "")))
            wrapped = f'<conversation_message role="{role}">{content}</conversation_message>'
            result.append(HumanMessage(content=wrapped) if is_student else AIMessage(content=wrapped))
        return result

    @staticmethod
    def _output_layer() -> SystemMessage:
        return SystemMessage(content=OUTPUT_REQUIREMENTS)
