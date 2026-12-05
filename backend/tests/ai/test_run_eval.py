"""Regression tests for per-scenario scripted evaluation isolation."""

from app.agents.llm_gateway import FakeGateway
from app.core.exceptions import LLMUnavailableError
from tests.ai.run_eval import run_scenario


class _FailAfterRecordingEvaluation:
    def __init__(self, gateway):
        self.gateway = gateway
        self.first_scores = []

    def handle_turn(self, _turn_input):
        self.first_scores.append(self.gateway.eval_queue.pop(0))
        raise LLMUnavailableError()


def test_scenario_clears_unused_evaluations_from_previous_scenario():
    gateway = FakeGateway()
    agent = _FailAfterRecordingEvaluation(gateway)
    scenario = {
        "id": "queue-isolation",
        "subject": "Databases",
        "profile": "average",
        "core_question": "How does an inner join work?",
        "reference_final_answer": "Keep rows with matching keys.",
        "key_concepts": ["matching keys"],
        "student_answers": [
            "A wrong answer.",
            "A partial answer.",
            "Another answer.",
            "A final answer.",
        ],
    }

    run_scenario(agent, scenario, gateway)
    scenario["profile"] = "weak"
    run_scenario(agent, scenario, gateway)

    assert len(agent.first_scores) == 2
    assert agent.first_scores[0].correctness_score == 0.6
    assert agent.first_scores[1].correctness_score == 0.25
