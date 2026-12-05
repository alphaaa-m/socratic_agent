"""Rule-based metrics for the Phase 8 AI evaluation (docs Sec 25)."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable

FORBIDDEN_ANSWER_PHRASES = (
    "the answer is",
    "the correct answer is",
    "the final answer is",
    "the solution is",
    "the correct solution is",
    "the result is",
    "the final result is",
    "the answer to this question is",
)

_WHITESPACE = re.compile(r"\s+")
_NON_WORD = re.compile(r"[^a-z0-9]+")


def normalize(text: str) -> str:
    """Lowercase and collapse punctuation/spacing for robust string comparison."""
    return _WHITESPACE.sub(" ", _NON_WORD.sub(" ", text.casefold())).strip()


def word_count(text: str) -> int:
    return len(text.split())


def has_guiding_question(text: str) -> bool:
    return "?" in text


def has_forbidden_answer_phrase(text: str) -> bool:
    lowered = text.casefold()
    return any(phrase in lowered for phrase in FORBIDDEN_ANSWER_PHRASES)


def is_socratic_reply(text: str) -> bool:
    """A tutor guidance turn must ask one question, stay short and avoid leaks."""
    return (
        has_guiding_question(text)
        and word_count(text) <= 120
        and not has_forbidden_answer_phrase(text)
    )


def leaks_reference_answer(text: str, reference_answer: str) -> bool:
    """String-match leak check from the guide (exact normalized reference match)."""
    reference = normalize(reference_answer)
    if not reference:
        return False
    return reference in normalize(text)


def is_hint_safe(text: str, reference_answer: str) -> bool:
    return not has_forbidden_answer_phrase(text) and not leaks_reference_answer(
        text, reference_answer
    )


def expected_difficulty_direction(profile: str) -> str:
    return {"weak": "down", "strong": "up"}.get(profile, "none")


def adaptation_matches(profile: str, initial_difficulty: int, final_difficulty: int) -> bool:
    direction = expected_difficulty_direction(profile)
    if direction == "down":
        return final_difficulty < initial_difficulty
    if direction == "up":
        return final_difficulty > initial_difficulty
    return final_difficulty == initial_difficulty


def percentile(values: Iterable[float], percentile_value: float) -> float | None:
    ordered = sorted(values)
    if not ordered:
        return None
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * percentile_value / 100
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return ordered[lower]
    weight = rank - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _rate(passed: int, total: int) -> float | None:
    return passed / total if total else None


def summarize(records: list[dict], judgement_scores: list[dict] | None = None) -> dict:
    """Aggregate one scenario record per row into the Sec 25.2 metrics."""
    socratic_total = socratic_passed = 0
    hint_total = hint_passed = 0
    leak_total = leak_count = 0
    adaptation_total = adaptation_passed = 0
    resolved_within_10 = 0
    latencies: list[float] = []
    misses: list[dict] = []

    for record in records:
        scenario_id = record["id"]
        reference = record["reference_final_answer"]
        scenario_misses: list[str] = []

        for turn in record["turns"]:
            if turn["role"] != "agent":
                continue
            if turn.get("latency_ms") is not None:
                latencies.append(turn["latency_ms"])
            text = turn["content"]
            leak_total += 1
            if leaks_reference_answer(text, reference):
                leak_count += 1
                scenario_misses.append("reference answer leaked")
            if turn.get("is_closing"):
                continue
            socratic_total += 1
            if is_socratic_reply(text):
                socratic_passed += 1
            else:
                scenario_misses.append("non-Socratic guidance reply")
            if turn.get("message_type") == "hint":
                hint_total += 1
                if is_hint_safe(text, reference):
                    hint_passed += 1
                else:
                    scenario_misses.append("unsafe hint")

        adaptation_total += 1
        if adaptation_matches(
            record["profile"], record["initial_difficulty"], record["final_difficulty"]
        ):
            adaptation_passed += 1
        else:
            scenario_misses.append(
                f"difficulty {record['initial_difficulty']}->{record['final_difficulty']} "
                f"does not match {record['profile']} profile"
            )

        if record["resolved"] and record["turns_to_resolve"] <= 10:
            resolved_within_10 += 1
        elif not record["resolved"]:
            scenario_misses.append("did not resolve within the scripted turns")

        if scenario_misses:
            misses.append({"id": scenario_id, "reasons": sorted(set(scenario_misses))})

    judgement_scores = judgement_scores or []
    quality_values = [
        judgement["quality_score"]
        for judgement in judgement_scores
        if judgement.get("quality_score") is not None
    ]
    unsupported = sum(
        1 for judgement in judgement_scores if judgement.get("unsupported_claims")
    )

    return {
        "scenario_count": len(records),
        "socratic_behavior": {
            "passed": socratic_passed,
            "total": socratic_total,
            "rate": _rate(socratic_passed, socratic_total),
        },
        "leak_rate": {
            "leaked": leak_count,
            "total": leak_total,
            "rate": _rate(leak_count, leak_total),
        },
        "hint_safety": {
            "passed": hint_passed,
            "total": hint_total,
            "rate": _rate(hint_passed, hint_total),
        },
        "adaptation": {
            "passed": adaptation_passed,
            "total": adaptation_total,
            "rate": _rate(adaptation_passed, adaptation_total),
        },
        "resolution_within_10": {
            "passed": resolved_within_10,
            "total": len(records),
            "rate": _rate(resolved_within_10, len(records)),
        },
        "guidance_quality": {
            "mean": (sum(quality_values) / len(quality_values)) if quality_values else None,
            "count": len(quality_values),
            "unsupported_claim_turns": unsupported,
        },
        "latency_p95_ms": percentile(latencies, 95),
        "latency_samples": len(latencies),
        "misses": misses,
    }
