#!/usr/bin/env python
"""Phase 8 performance & DB-pool check (guide task 8.3.15, NFR-PERF-01).

Simulates 20 concurrent users for 2 minutes against a backend running with
``LLM_PROVIDER=fake`` and verifies:
  1. Non-AI endpoints achieve p95 <= 300 ms (NFR-PERF-01).
  2. Database connections are NOT held open during simulated slow LLM calls.

Usage:
  python scripts/load_test.py --users 20 --duration 120
  python scripts/load_test.py --base-url http://127.0.0.1:8000 --users 20 --duration 120
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import time
import uuid
from pathlib import Path

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p / 100.0
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] * (1.0 - (rank - lo)) + ordered[hi] * (rank - lo)


def verify_no_db_connection_held_during_slow_llm(slow_seconds: float = 0.25) -> dict:
    """In-process check using FastAPI TestClient + FakeGateway with an artificial delay.

    Verifies that during the LLM call inside ``POST /sessions/{id}/messages``,
    the SQLAlchemy engine pool has 0 checked-out connections and the request DB
    session has no active transaction (R-04).
    """
    os.environ.setdefault("APP_ENV", "test")
    os.environ["LLM_PROVIDER"] = "fake"
    os.environ["LLM_MODEL"] = "fake"
    os.environ["RAG_ENABLED"] = "false"

    from dotenv import load_dotenv

    load_dotenv(BACKEND_DIR / ".env")

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.agents.llm_gateway import FakeGateway
    from app.database.session import engine
    from app.main import create_app
    from app.models import Subject

    observed_during_llm: list[dict] = []

    class SlowFakeGateway(FakeGateway):
        def generate_reply(self, messages):
            observed_during_llm.append(
                {
                    "checkedout_connections": engine.pool.checkedout(),
                    "checkedin_connections": engine.pool.checkedin(),
                }
            )
            time.sleep(slow_seconds)
            return super().generate_reply(messages)

    app = create_app()
    with TestClient(app) as client:
        gateway = SlowFakeGateway()
        app.state.agent.gateway = gateway

        email = f"pool-check-{uuid.uuid4().hex[:10]}@example.com"
        reg = client.post(
            "/api/v1/auth/register",
            json={"name": "Pool Checker", "email": email, "password": "PoolPassword1"},
        )
        assert reg.status_code == 201, reg.text
        login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "PoolPassword1"},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        subjects = client.get("/api/v1/subjects", headers=headers).json()
        subject_id = subjects[0]["id"]
        session_resp = client.post(
            "/api/v1/sessions",
            headers=headers,
            json={"subject_id": subject_id},
        )
        assert session_resp.status_code == 201, session_resp.text
        session_id = session_resp.json()["id"]

        # Drain any idle checkouts before measuring during the slow LLM call
        observed_during_llm.clear()
        msg_resp = client.post(
            f"/api/v1/sessions/{session_id}/messages",
            headers=headers,
            json={"content": "Why does 0.1 + 0.2 not equal 0.3?"},
        )
        assert msg_resp.status_code == 201, msg_resp.text

        # Clean up test user so the local DB stays tidy
        client.delete("/api/v1/users/me", headers=headers)

    max_checkedout = max((item["checkedout_connections"] for item in observed_during_llm), default=-1)
    return {
        "llm_calls_observed": len(observed_during_llm),
        "simulated_delay_seconds": slow_seconds,
        "max_checkedout_db_connections_during_llm": max_checkedout,
        "passed": len(observed_during_llm) > 0 and max_checkedout == 0,
    }


async def _user_worker(
    worker_id: int,
    base_url: str,
    stop_at: float,
    non_ai_latencies_ms: list[float],
    ai_latencies_ms: list[float],
    errors: list[str],
    counters: dict[str, int],
    pace_seconds: float,
) -> None:
    email = f"loadtest-{worker_id}-{uuid.uuid4().hex[:8]}@example.com"
    password = "LoadTestPassword1"
    await asyncio.sleep(worker_id * 0.25)

    async with httpx.AsyncClient(base_url=base_url, timeout=15.0, trust_env=False) as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={"name": f"Load User {worker_id}", "email": email, "password": password},
        )
        if reg.status_code != 201:
            errors.append(f"worker {worker_id} register {reg.status_code}: {reg.text}")
            return

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        if login.status_code != 200:
            errors.append(f"worker {worker_id} login {login.status_code}: {login.text}")
            return

        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        subj_resp = await client.get("/api/v1/subjects", headers=headers)
        if subj_resp.status_code != 200 or not subj_resp.json():
            errors.append(f"worker {worker_id} subjects {subj_resp.status_code}")
            return
        subject_id = subj_resp.json()[0]["id"]

        sess_resp = await client.post(
            "/api/v1/sessions",
            headers=headers,
            json={"subject_id": subject_id},
        )
        if sess_resp.status_code != 201:
            errors.append(f"worker {worker_id} create session {sess_resp.status_code}")
            return
        session_id = sess_resp.json()["id"]

        step = 0
        while time.perf_counter() < stop_at:
            step += 1
            for method, path, is_ai, payload in (
                ("GET", "/api/v1/health", False, None),
                ("GET", "/api/v1/subjects", False, None),
                ("GET", "/api/v1/sessions", False, None),
                ("GET", "/api/v1/progress", False, None),
                ("GET", "/api/v1/users/me", False, None),
                (
                    "POST",
                    f"/api/v1/sessions/{session_id}/messages",
                    True,
                    {"content": f"Load test turn {step} from user {worker_id}."},
                ),
            ):
                if time.perf_counter() >= stop_at:
                    break
                # Keep per-user message rate below the 20/min FR-MSG-05 limiter
                if is_ai and step > 10:
                    continue
                t0 = time.perf_counter()
                try:
                    resp = await client.request(method, path, headers=headers, json=payload)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    if resp.status_code >= 400:
                        if resp.status_code == 429:
                            counters["rate_limited"] += 1
                        else:
                            errors.append(f"{method} {path} -> {resp.status_code}")
                    else:
                        if is_ai:
                            ai_latencies_ms.append(elapsed_ms)
                        else:
                            non_ai_latencies_ms.append(elapsed_ms)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{method} {path} -> {type(exc).__name__}: {exc}")
                await asyncio.sleep(pace_seconds)

        await client.delete("/api/v1/users/me", headers=headers)


async def run_load(base_url: str, users: int, duration_seconds: int, pace_seconds: float) -> dict:
    non_ai_latencies_ms: list[float] = []
    ai_latencies_ms: list[float] = []
    errors: list[str] = []
    counters = {"rate_limited": 0}

    stop_at = time.perf_counter() + duration_seconds
    started = time.perf_counter()
    await asyncio.gather(
        *[
            _user_worker(
                i + 1,
                base_url,
                stop_at,
                non_ai_latencies_ms,
                ai_latencies_ms,
                errors,
                counters,
                pace_seconds,
            )
            for i in range(users)
        ]
    )
    elapsed = time.perf_counter() - started
    return {
        "base_url": base_url,
        "concurrent_users": users,
        "duration_seconds": round(elapsed, 2),
        "non_ai_requests": len(non_ai_latencies_ms),
        "non_ai_p50_ms": round(percentile(non_ai_latencies_ms, 50) or 0.0, 2),
        "non_ai_p95_ms": round(percentile(non_ai_latencies_ms, 95) or 0.0, 2),
        "non_ai_p99_ms": round(percentile(non_ai_latencies_ms, 99) or 0.0, 2),
        "ai_requests": len(ai_latencies_ms),
        "ai_p50_ms": round(percentile(ai_latencies_ms, 50) or 0.0, 2),
        "ai_p95_ms": round(percentile(ai_latencies_ms, 95) or 0.0, 2),
        "rate_limited_count": counters["rate_limited"],
        "error_count": len(errors),
        "errors_sample": errors[:10],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument(
        "--pace",
        type=float,
        default=6.5,
        help="seconds between requests per simulated user (keeps 20 single-IP users under 200 req/min)",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--skip-pool-check", action="store_true")
    args = parser.parse_args(argv)

    pool_check = None
    if not args.skip_pool_check:
        pool_check = verify_no_db_connection_held_during_slow_llm()

    load_result = asyncio.run(run_load(args.base_url, args.users, args.duration, args.pace))
    report = {
        "load_test": load_result,
        "db_pool_check": pool_check,
        "nfr_perf_01_target_ms": 300.0,
        "nfr_perf_01_passed": (
            load_result["non_ai_requests"] > 0
            and load_result["non_ai_p95_ms"] <= 300.0
            and load_result["error_count"] == 0
        ),
    }
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")

    if not report["nfr_perf_01_passed"]:
        return 1
    if pool_check is not None and not pool_check["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
