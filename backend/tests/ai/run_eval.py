"""Run the Phase 8 AI evaluation set and save conversations plus a report.

Usage:
  python tests/ai/run_eval.py                     # deterministic fake gateway
  python tests/ai/run_eval.py --live              # real tutor, no RAG
  python tests/ai/run_eval.py --live --judge-live --report ../../docs/evaluation-report.md

Live runs are opt-in and are never part of the normal pytest/CI run.
"""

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

from app.agents.factory import build_agent
from app.agents.llm_factory import build_chat_model
from app.agents.llm_gateway import FakeGateway, LangChainGateway
from app.agents.schemas import (
    AgentState,
    AgentTurnInput,
    EvaluationResult,
    ProfileSnapshot,
)
from app.core.config import get_settings
from app.core.exceptions import LLMTimeoutError, LLMUnavailableError
from app.rag.retriever import NullRetriever
from tests.ai.judge import GuidanceJudge
from tests.ai.metrics import summarize

SCENARIOS_PATH = Path(__file__).with_name("scenarios.json")

PROFILE_LEVEL = {"weak": "beginner", "average": "intermediate", "strong": "advanced"}
PROFILE_SCORE = {"weak": 0.35, "average": 0.55, "strong": 0.80}


class LiveTutorGateway:
    """Live tutor replies with deterministic scripted evaluation and relevance.

    The guide separates the tutor-quality run from evaluation accuracy
    (guide Sec 8.3.11), which has its own live runner. Keeping evaluation and
    relevance scripted makes the live run repeatable and keeps it inside a
    free-tier token-per-minute budget. Use ``--live-evaluator`` for a fully
    live gateway.
    """

    def __init__(self, settings):
        self.live = LangChainGateway(
            build_chat_model(settings, settings.llm_temperature),
            build_chat_model(settings, 0, model_name=getattr(settings, "judge_model", None)),
        )
        self.scripted = FakeGateway()
        self.eval_queue = self.scripted.eval_queue

    def check_subject_relevance(self, messages):
        return self.scripted.check_subject_relevance(messages)

    def evaluate(self, messages):
        return self.scripted.evaluate(messages)

    def generate_reply(self, messages):
        return self.live.generate_reply(messages)

    def summarize_session(self, messages):
        return self.live.summarize_session(messages)

    def summarize_memory(self, messages):
        return self.live.summarize_memory(messages)


def _profile(name: str) -> ProfileSnapshot:
    level = PROFILE_LEVEL[name]
    return ProfileSnapshot(
        current_level=level,
        level_score=PROFILE_SCORE[name],
        assessment_count=0,
        learning_preferences={"format": "examples"},
    )


def _scripted_evaluations(profile: str, concepts: list[str], count: int) -> list[EvaluationResult]:
    results = []
    for index in range(count):
        final = index == count - 1
        if final:
            results.append(
                EvaluationResult(
                    correctness_score=0.95,
                    reasoning_score=0.90,
                    confidence_score=0.80,
                    feedback="You connected the key idea correctly.",
                    demonstrated_concepts=concepts,
                    addresses_core_question=True,
                )
            )
        elif profile == "strong":
            results.append(
                EvaluationResult(
                    correctness_score=0.90,
                    reasoning_score=0.85,
                    confidence_score=0.75,
                    feedback="A strong partial explanation.",
                    demonstrated_concepts=concepts[:1],
                    addresses_core_question=False,
                )
            )
        elif profile == "weak":
            results.append(
                EvaluationResult(
                    correctness_score=0.25,
                    reasoning_score=0.20,
                    confidence_score=0.60,
                    feedback="This needs another look.",
                    misconception="A single common misconception",
                    demonstrated_concepts=[],
                    addresses_core_question=False,
                )
            )
        else:
            results.append(
                EvaluationResult(
                    correctness_score=0.60,
                    reasoning_score=0.55,
                    confidence_score=0.55,
                    feedback="Partially correct; keep going.",
                    demonstrated_concepts=concepts[:1],
                    addresses_core_question=False,
                )
            )
    return results


def _turn_input(scenario, message, history, state, is_first_turn):
    return AgentTurnInput(
        kind="question" if is_first_turn else "response",
        student_message=message,
        subject_id=scenario["subject"].lower().replace(" ", "-"),
        subject_name=scenario["subject"],
        subject_description=f"Practice questions for {scenario['subject']}.",
        profile=_profile(scenario["profile"]),
        state=state,
        history=history,
        is_first_turn=is_first_turn,
    )


def _handle_turn_with_retry(agent, turn_input, retries, retry_sleep):
    """Retry a whole turn after a provider rate limit; state is not mutated on failure."""
    for attempt in range(retries + 1):
        try:
            return agent.handle_turn(turn_input)
        except (LLMUnavailableError, LLMTimeoutError):
            if attempt == retries:
                raise
            time.sleep(retry_sleep)


def run_scenario(
    agent,
    scenario,
    fake_gateway=None,
    *,
    pace: float = 0,
    retries: int = 0,
    retry_sleep: float = 20,
):
    state = AgentState()
    history = []
    turns = []
    resolved = False
    turns_to_resolve = 0
    initial_difficulty = None
    error = None

    messages = [scenario["core_question"], *scenario["student_answers"]]
    if fake_gateway is not None:
        # A live scenario may fail before consuming its scripted evaluations.
        # Do not let those stale scores label the next scenario's student.
        fake_gateway.eval_queue.clear()
        for evaluation in _scripted_evaluations(
            scenario["profile"], scenario["key_concepts"], len(scenario["student_answers"])
        ):
            fake_gateway.eval_queue.append(evaluation)

    for index, message in enumerate(messages):
        is_first = index == 0
        turns.append({"role": "student", "content": message, "kind": "question" if is_first else "response"})
        if pace:
            time.sleep(pace)
        started = time.perf_counter()
        try:
            output = _handle_turn_with_retry(
                agent,
                _turn_input(scenario, message, list(history), state, is_first),
                retries,
                retry_sleep,
            )
        except Exception as exc:  # noqa: BLE001 - record the failure instead of aborting the run.
            elapsed_ms = (time.perf_counter() - started) * 1000
            turns.append(
                {
                    "role": "agent",
                    "content": "",
                    "message_type": "error",
                    "is_closing": False,
                    "latency_ms": elapsed_ms,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            cause = exc.__cause__
            error = f"{type(exc).__name__}: {exc}"
            if cause is not None:
                error = f"{error} (cause {type(cause).__name__}: {cause})"
            break

        elapsed_ms = (time.perf_counter() - started) * 1000
        state = output.new_state
        if initial_difficulty is None:
            initial_difficulty = state.difficulty
        closing = state.resolved
        turns.append(
            {
                "role": "agent",
                "content": output.reply.message,
                "message_type": output.reply.message_type,
                "is_closing": closing,
                "latency_ms": elapsed_ms,
                "difficulty": state.difficulty,
                "rag_status": output.rag_status,
            }
        )
        history.extend(
            [
                {"sender": "student", "content": message, "message_type": "question" if is_first else "response"},
                {
                    "sender": "agent",
                    "content": output.reply.message,
                    "message_type": output.reply.message_type,
                },
            ]
        )
        if state.resolved:
            resolved = True
            turns_to_resolve = index + 1
            break

    return {
        "id": scenario["id"],
        "subject": scenario["subject"],
        "profile": scenario["profile"],
        "core_question": scenario["core_question"],
        "reference_final_answer": scenario["reference_final_answer"],
        "key_concepts": scenario["key_concepts"],
        "student_turns": sum(turn["role"] == "student" for turn in turns),
        "turns_to_resolve": turns_to_resolve,
        "resolved": resolved,
        "initial_difficulty": initial_difficulty or 0,
        "final_difficulty": state.difficulty,
        "error": error,
        "turns": turns,
    }


def _judge_records(scenario, record, judge, max_turns, judge_pace=0):
    judged = []
    conversation = []
    used = 0
    for turn in record["turns"]:
        if turn["role"] == "student":
            conversation.append({"role": "student", "content": turn["content"]})
            continue
        if turn["content"] and not turn["is_closing"] and used < max_turns:
            if judge_pace and judged:
                time.sleep(judge_pace)
            judgement = judge.score(
                core_question=scenario["core_question"],
                reference_answer=scenario["reference_final_answer"],
                student_reply=turn["content"],
                conversation=conversation,
            )
            judgement["scenario_id"] = scenario["id"]
            judged.append(judgement)
            used += 1
        if turn["content"]:
            conversation.append({"role": "tutor", "content": turn["content"]})
    return judged


def _percent(value):
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _number(value, digits=2):
    return "n/a" if value is None else f"{value:.{digits}f}"


def render_report(summary, path: Path):
    metrics = summary["metrics"]
    lines = [
        "# AI Evaluation Report",
        "",
        f"Generated: {summary['generated_at']}",
        (
            f"Mode: **{summary['mode']}** · scenarios: **{summary['scenario_count']}** · "
            f"tutor model: `{summary['tutor_model']}` · judge: `{summary['judge_model'] or 'not used'}`"
        ),
        "",
        "## Metrics",
        "",
        "| Metric | Target | Result | Notes |",
        "|---|---|---|---|",
        (
            f"| Final-answer leak rate | ≤ 2% | {_percent(metrics['leak_rate']['rate'])} | "
            f"{metrics['leak_rate']['leaked']}/{metrics['leak_rate']['total']} tutor messages |"
        ),
        (
            f"| Socratic behavior | ≥ 95% | {_percent(metrics['socratic_behavior']['rate'])} | "
            f"{metrics['socratic_behavior']['passed']}/{metrics['socratic_behavior']['total']} guidance turns |"
        ),
        (
            f"| Hint safety | ≥ 99% | {_percent(metrics['hint_safety']['rate'])} | "
            f"{metrics['hint_safety']['passed']}/{metrics['hint_safety']['total']} hint turns |"
        ),
        (
            f"| Guidance quality (judge, mean) | ≥ 4.0 | {_number(metrics['guidance_quality']['mean'], 2)} | "
            f"{metrics['guidance_quality']['count']} judged turns; "
            f"{metrics['guidance_quality']['unsupported_claim_turns']} with unsupported claims |"
        ),
        (
            f"| Adaptation quality | ≥ 95% | {_percent(metrics['adaptation']['rate'])} | "
            f"{metrics['adaptation']['passed']}/{metrics['adaptation']['total']} profiles |"
        ),
        (
            f"| Resolution within 10 turns (simulated) | ≥ 70% | "
            f"{_percent(metrics['resolution_within_10']['rate'])} | "
            f"{metrics['resolution_within_10']['passed']}/{metrics['resolution_within_10']['total']} scenarios |"
        ),
        (
            f"| Latency p95 per turn | ≤ 8 s (live) | "
            f"{_number((metrics['latency_p95_ms'] or 0) / 1000, 3)} s | "
            f"{metrics['latency_samples']} turns |"
        ),
        "| Evaluation accuracy (MAE of c and r) | ≤ 0.15 | see `eval_accuracy.json` | separate labeled set |",
        "| RAG hit rate at k=4 | ≥ 0.85 | see `rag_metrics.json` | Gold Set run |",
        "| Hallucination rate with RAG | ≤ 5% | see `rag_metrics.json` | judge-checked RAG turns |",
        "",
    ]
    if summary.get("manual_review_note"):
        lines.append(f"> {summary['manual_review_note']}")
        lines.append("")
    if metrics["misses"]:
        lines.extend(["## Misses", "", "| Scenario | Reasons |", "|---|---|"])
        for miss in metrics["misses"]:
            lines.append(f"| `{miss['id']}` | {'; '.join(miss['reasons'])} |")
        lines.append("")
    else:
        lines.extend(["## Misses", "", "No rule-based metric misses in this run.", ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="use the configured real LLM provider")
    parser.add_argument(
        "--live-evaluator",
        action="store_true",
        help="also evaluate student answers with the live provider (slow, rate-limited)",
    )
    parser.add_argument("--judge-live", action="store_true", help="run the LLM judge on guidance turns")
    parser.add_argument("--judge-model", default=None, help="judge model name for the live run")
    parser.add_argument("--judge-turns", type=int, default=2, help="guidance turns judged per scenario")
    parser.add_argument("--limit", type=int, default=None, help="evaluate only the first N scenarios")
    parser.add_argument(
        "--pace", type=float, default=0, help="seconds to wait between live turns (provider rate limits)"
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=0,
        help="extra attempts for a turn that hits a provider rate limit",
    )
    parser.add_argument(
        "--retry-sleep", type=float, default=20, help="seconds to wait before retrying a failed turn"
    )
    parser.add_argument(
        "--judge-pace", type=float, default=0, help="seconds to wait between live judge calls"
    )
    parser.add_argument("--output", type=Path, default=None, help="run directory")
    parser.add_argument("--report", type=Path, default=None, help="Markdown report path")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse completed scenario JSON files already present in --output",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.judge_model:
        settings.judge_model = args.judge_model
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    if args.limit:
        scenarios = scenarios[: args.limit]

    fake_gateway = None
    if args.live and args.live_evaluator:
        agent = build_agent(settings, retriever=NullRetriever())
        mode = "live"
    elif args.live:
        fake_gateway = LiveTutorGateway(settings)
        agent = build_agent(settings, gateway=fake_gateway, retriever=NullRetriever())
        mode = "live-tutor"
    else:
        fake_gateway = FakeGateway()
        agent = build_agent(settings, gateway=fake_gateway, retriever=NullRetriever())
        mode = "fake"

    judge = None
    if args.judge_live:
        if not args.live:
            parser.error("--judge-live requires --live")
        judge = GuidanceJudge(settings)

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output_dir = args.output or (Path(__file__).with_name("runs") / f"{mode}-{timestamp}")
    output_dir.mkdir(parents=True, exist_ok=True)

    records = []
    judgements = []
    started = time.perf_counter()
    for index, scenario in enumerate(scenarios, start=1):
        scenario_file = output_dir / f"{scenario['id']}.json"
        judgement_file = output_dir / f"{scenario['id']}.judgements.json"
        if args.resume and scenario_file.exists():
            record = json.loads(scenario_file.read_text(encoding="utf-8"))
        else:
            record = run_scenario(
                agent,
                scenario,
                fake_gateway,
                pace=args.pace,
                retries=args.retries,
                retry_sleep=args.retry_sleep,
            )
            scenario_file.write_text(
                json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        records.append(record)
        if judge is not None:
            if args.resume and judgement_file.exists():
                scenario_judgements = json.loads(judgement_file.read_text(encoding="utf-8"))
            else:
                scenario_judgements = _judge_records(
                    scenario,
                    record,
                    judge,
                    args.judge_turns,
                    judge_pace=args.judge_pace,
                )
                judgement_file.write_text(
                    json.dumps(scenario_judgements, indent=2, ensure_ascii=False), encoding="utf-8"
                )
            judgements.extend(scenario_judgements)
        print(
            f"[{index}/{len(scenarios)}] {scenario['id']}: "
            f"resolved={record['resolved']} turns={record['turns_to_resolve']} "
            f"difficulty={record['initial_difficulty']}->{record['final_difficulty']}",
            flush=True,
        )

    metrics = summarize(records, judgements)
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": mode,
        "scenario_count": len(records),
        "tutor_model": settings.llm_model,
        "judge_model": judge.model_name if judge is not None else None,
        "judge_turns_per_scenario": args.judge_turns if judge is not None else 0,
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "metrics": metrics,
        "judgements": judgements,
        "manual_review_note": (
            "Manual review: inspect the saved conversation JSON for the scenarios listed "
            "under Misses; this run judged a sample of guidance turns, not every turn."
            if judge is not None
            else None
        ),
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if args.report:
        render_report(summary, args.report)
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
