"""Unit tests for Phase 6 progress helpers (§15.5 / §15.6)."""

from app.services.progress_service import (
    merge_strengths,
    merge_weaknesses,
    session_score,
    update_mastery,
)


def test_session_score_last_three():
    assert session_score([0.355, 0.855, 0.9275], 1) == 0.6625


def test_session_score_fewer_than_three():
    assert abs(session_score([0.8, 0.9], 0) - 0.85) < 1e-9


def test_session_score_single_value():
    assert session_score([0.5], 0) == 0.5


def test_session_score_empty_history():
    assert session_score([], 0) == 0.0
    assert session_score(None, 0) == 0.0


def test_session_score_hint_penalty_cap():
    # max 4 hints → penalty 0.20
    assert session_score([0.9, 0.9, 0.9], 4) == 0.7
    assert session_score([0.9, 0.9, 0.9], 10) == 0.7


def test_session_score_never_below_zero():
    assert session_score([0.1, 0.1, 0.1], 10) == 0.0


def test_update_mastery_first_session():
    assert update_mastery(0.0, 0.6625, True) == 0.6625


def test_update_mastery_ema():
    # 0.70 * 0.663 + 0.30 * 0.8 = 0.4641 + 0.24 = 0.7041
    assert update_mastery(0.663, 0.8, False) == 0.7041


def test_merge_strengths_increments_count():
    existing = [{"name": "fractions", "count": 2, "last_seen_at": "2026-01-01"}]
    result = merge_strengths(existing, ["fractions"], "2026-02-01")
    assert result[0]["count"] == 3
    assert result[0]["last_seen_at"] == "2026-02-01"


def test_merge_strengths_adds_new():
    result = merge_strengths([], ["algebra", "geometry"], "2026-01-01")
    assert len(result) == 2
    assert result[0]["count"] == 1


def test_merge_strengths_limit_ten():
    existing = [
        {"name": f"c{i}", "count": i, "last_seen_at": "2026-01-01"}
        for i in range(10)
    ]
    result = merge_strengths(existing, ["new"], "2026-02-01")
    assert len(result) == 10
    names = {e["name"] for e in result}
    assert "new" in names
    # lowest count (c0) leaves first
    assert "c0" not in names


def test_merge_weaknesses_increments_count():
    existing = [{"name": "misconception-a", "count": 1, "last_seen_at": "2026-01-01"}]
    result = merge_weaknesses(existing, ["misconception-a"], "2026-02-01")
    assert result[0]["count"] == 2


def test_merge_weaknesses_limit_ten():
    existing = [
        {"name": f"w{i}", "count": i, "last_seen_at": "2026-01-01"}
        for i in range(10)
    ]
    result = merge_weaknesses(existing, ["new"], "2026-02-01")
    assert len(result) == 10
    names = {e["name"] for e in result}
    assert "w0" not in names  # lowest count leaves first