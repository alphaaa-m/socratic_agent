"""Compare evaluator scores with 40 hand-labelled answers (guide task 8.3.11)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.capabilities.response_evaluator import ResponseEvaluator
from app.agents.factory import build_agent
from app.agents.schemas import (
    AgentState,
    AgentTurnInput,
    ProfileSnapshot,
)
from app.core.config import get_settings
from app.core.exceptions import LLMTimeoutError, LLMUnavailableError
from app.rag.retriever import NullRetriever

ANSWERS_PATH = Path(__file__).with_name("eval_answers.json")


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _bucket(score: float) -> str:
    if score >= 0.75:
        return "correct"
    if score >= 0.35:
        return "partial"
    return "wrong"


def _cohens_kappa(labels: list[str], preds: list[str]) -> float | None:
    n = len(labels)
    if not n:
        return None
    classes = ("wrong", "partial", "correct")
    observed = sum(a == b for a, b in zip(labels, preds, strict=True)) / n
    expected = sum(
        (labels.count(c) / n) * (preds.count(c) / n) for c in classes
    )
    if expected == 1.0:
        return 1.0
    return (observed - expected) / (1.0 - expected)


def compare(predictions: list[dict]) -> dict:
    correctness_errors = [
        abs(item["correctness_score"] - item["correctness_label"]) for item in predictions
    ]
    reasoning_errors = [
        abs(item["reasoning_score"] - item["reasoning_label"]) for item in predictions
    ]
    agreements = [
        abs(item["correctness_score"] - item["correctness_label"]) <= 0.25
        and abs(item["reasoning_score"] - item["reasoning_label"]) <= 0.25
        for item in predictions
    ]
    c_labels = [_bucket(item["correctness_label"]) for item in predictions]
    c_preds = [_bucket(item["correctness_score"]) for item in predictions]
    r_labels = [_bucket(item["reasoning_label"]) for item in predictions]
    r_preds = [_bucket(item["reasoning_score"]) for item in predictions]
    return {
        "items": len(predictions),
        "correctness_mae": mean(correctness_errors),
        "reasoning_mae": mean(reasoning_errors),
        "combined_mae": mean(correctness_errors + reasoning_errors),
        "correctness_kappa": _cohens_kappa(c_labels, c_preds),
        "reasoning_kappa": _cohens_kappa(r_labels, r_preds),
        "agreement_rate": mean([1.0 if item else 0.0 for item in agreements]),
        "predictions": predictions,
    }


def _turn(item) -> AgentTurnInput:
    return AgentTurnInput(
        kind="response",
        student_message=item["student_answer"],
        subject_id=item["subject"].lower().replace(" ", "-"),
        subject_name=item["subject"],
        subject_description=f"Practice questions for {item['subject']}.",
        profile=ProfileSnapshot(
            current_level="intermediate",
            level_score=0.55,
            assessment_count=0,
        ),
        state=AgentState(core_question=item["question"]),
        history=[],
        is_first_turn=False,
    )


def _evaluate_with_retry(evaluator, turn, retries: int, retry_sleep: float):
    for attempt in range(retries + 1):
        try:
            return evaluator.evaluate(turn, turn.state, [])
        except (LLMUnavailableError, LLMTimeoutError):
            if attempt == retries:
                raise
            time.sleep(retry_sleep)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="use the configured real judge model")
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--pace", type=float, default=1.0, help="seconds to wait between live calls")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry-sleep", type=float, default=15.0)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("eval_accuracy.json"))
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)

    items = json.loads(ANSWERS_PATH.read_text(encoding="utf-8"))
    if args.limit:
        items = items[: args.limit]
    if not args.live:
        parser.error("evaluation accuracy measures a live judge; pass --live")

    settings = get_settings()
    if args.judge_model:
        settings.judge_model = args.judge_model
    agent = build_agent(settings, retriever=NullRetriever())
    evaluator = ResponseEvaluator(agent.gateway)

    predictions = []
    for index, item in enumerate(items, start=1):
        if args.pace and index > 1:
            time.sleep(args.pace)
        turn = _turn(item)
        result = _evaluate_with_retry(evaluator, turn, args.retries, args.retry_sleep)
        prediction = {
            "id": item["id"],
            "question": item["question"],
            "student_answer": item["student_answer"],
            "correctness_label": item["correctness_label"],
            "reasoning_label": item["reasoning_label"],
            "correctness_score": result.correctness_score,
            "reasoning_score": result.reasoning_score,
            "feedback": result.feedback,
            "addresses_core_question": result.addresses_core_question,
        }
        predictions.append(prediction)
        print(
            f"[{index}/{len(items)}] {item['id']}: "
            f"c={result.correctness_score:.2f} (label {item['correctness_label']}) "
            f"r={result.reasoning_score:.2f} (label {item['reasoning_label']})"
        )

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "judge_model": settings.judge_model or settings.llm_model,
        **compare(predictions),
    }
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: report[key] for key in report if key != "predictions"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
