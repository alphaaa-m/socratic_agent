#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

export APP_ENV="test"
export DATABASE_URL="${DATABASE_URL:-postgresql://postgres:postgres123@localhost:5432/socratic_agent}"
export JWT_SECRET="${JWT_SECRET:-e2e-test-secret-key-at-least-32-bytes}"
export LLM_PROVIDER="fake"
export LLM_MODEL="fake"
export FAKE_GATEWAY_RESOLVE_AFTER="${FAKE_GATEWAY_RESOLVE_AFTER:-2}"
export RAG_ENABLED="${RAG_ENABLED:-true}"
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export TRANSFORMERS_OFFLINE="${TRANSFORMERS_OFFLINE:-1}"
export E2E_ADMIN_EMAIL="${E2E_ADMIN_EMAIL:-e2e-admin@example.com}"
export E2E_ADMIN_PASSWORD="${E2E_ADMIN_PASSWORD:-E2eAdminPass123}"
export BACKEND_API_URL="${BACKEND_API_URL:-http://127.0.0.1:8000/api/v1}"
export E2E_BASE_URL="${E2E_BASE_URL:-http://127.0.0.1:3000}"

TMP_FAISS_DIR="$(mktemp -d)"
export FAISS_INDEX_DIR="$TMP_FAISS_DIR"

PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "$PYTHON_BIN" ]; then
  if [ -x "$BACKEND_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$BACKEND_DIR/.venv/bin/python"
  elif [ -x "$BACKEND_DIR/.venv/Scripts/python.exe" ]; then
    PYTHON_BIN="$BACKEND_DIR/.venv/Scripts/python.exe"
  else
    PYTHON_BIN="python"
  fi
fi

"$PYTHON_BIN" - <<'PY'
import socket
import sys

for port in (8000, 3000):
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            print(f"Port {port} is already in use; stop that service before running E2E.", file=sys.stderr)
            raise SystemExit(1)
PY

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  local exit_code=$?
  if [ -n "$FRONTEND_PID" ]; then
    kill "$FRONTEND_PID" 2>/dev/null || true
    wait "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [ -n "$BACKEND_PID" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
  rm -rf "$TMP_FAISS_DIR"
  exit "$exit_code"
}
trap cleanup EXIT INT TERM

echo "==> Running migrations and seeding default subjects"
(
  cd "$BACKEND_DIR"
  "$PYTHON_BIN" -m alembic upgrade head
  "$PYTHON_BIN" scripts/seed.py
  "$PYTHON_BIN" - <<'PY'
import os
from sqlalchemy import select
from app.auth.passwords import hash_password
from app.database.session import SessionLocal
from app.models import LearnerProfile, User

email = os.environ["E2E_ADMIN_EMAIL"].lower()
password = os.environ["E2E_ADMIN_PASSWORD"]
with SessionLocal() as db, db.begin():
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            name="E2E Administrator",
            email=email,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(LearnerProfile(user_id=user.id))
    else:
        user.password_hash = hash_password(password)
        user.role = "admin"
        user.is_active = True
print("E2E admin ready:", email)
PY
)

echo "==> Starting backend on 127.0.0.1:8000"
(
  cd "$BACKEND_DIR"
  exec "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
BACKEND_PID=$!

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:8000/api/v1/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! curl -fsS "http://127.0.0.1:8000/api/v1/health" >/dev/null 2>&1; then
  echo "Backend failed to become healthy" >&2
  exit 1
fi

echo "==> Building frontend"
(
  cd "$FRONTEND_DIR"
  npm run build
)

echo "==> Starting frontend on 127.0.0.1:3000"
(
  cd "$FRONTEND_DIR"
  exec node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3000
) &
FRONTEND_PID=$!

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:3000/login" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! curl -fsS "http://127.0.0.1:3000/login" >/dev/null 2>&1; then
  echo "Frontend failed to become ready" >&2
  exit 1
fi

echo "==> Running Playwright E2E suite"
(
  cd "$FRONTEND_DIR"
  npx playwright test "$@"
)
