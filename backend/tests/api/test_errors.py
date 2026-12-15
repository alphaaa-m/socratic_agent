"""API error contract tests for every applicable row of Sec 27.2.

Each test asserts the status, the standard error body (Sec 18.2), and the
request ID.  Turn-level failures also assert that nothing was persisted.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.auth.jwt import ACCESS, create_token
from app.auth.passwords import hash_password
from app.core.config import get_settings
from app.core.exceptions import LLMTimeoutError
from app.database.session import get_db
from app.main import create_app
from app.models import (
    DocumentChunk,
    KnowledgeDocument,
    LearningSession,
    Message,
    Subject,
    User,
)
from app.services.session_service import SessionService
from tests.phase_1.conftest import PASSWORD, register
from tests.phase_2.conftest import authorization_for
from tests.topic_helpers import make_indexed_topic

API = "/api/v1"


def _assert_error(response, status, code, *, expect_header=True):
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"]
    assert isinstance(error["details"], list)
    assert error["request_id"]
    if expect_header:
        assert response.headers["X-Request-ID"] == error["request_id"]
    return error


def _default_subject(db):
    subject = db.scalar(select(Subject).where(Subject.owner_id.is_(None)))
    assert subject is not None, "the default subject seed must be present"
    return subject


def _student_session(client, db, email):
    account = register(client, email=email)
    headers = authorization_for(client, account["email"])
    subject = Subject(name=f"Error subject {uuid.uuid4().hex[:8]}", owner_id=uuid.UUID(account["id"]))
    db.add(subject)
    db.flush()
    topic = make_indexed_topic(db, subject)
    response = client.post(
        f"{API}/sessions", headers=headers, json={"subject_id": str(subject.id), "topic_id": str(topic.id)}
    )
    assert response.status_code == 201, response.text
    return account, headers, response.json()["id"], subject


def _admin_headers(db):
    admin = User(
        name="Error Admin",
        email=f"error-admin-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password(PASSWORD),
        role="admin",
    )
    db.add(admin)
    db.flush()
    return {"Authorization": f"Bearer {create_token(admin.id, 'admin', ACCESS, timedelta(minutes=30))}"}


def test_validation_failure_has_field_details_and_a_request_id(client):
    response = client.post(
        f"{API}/auth/register",
        json={"name": "", "email": "not-an-email", "password": "short"},
    )

    error = _assert_error(response, 422, "VALIDATION_ERROR")
    fields = {detail["field"] for detail in error["details"]}
    assert {"body.name", "body.email", "body.password"} <= fields


def test_authentication_failures_use_distinct_codes(client):
    missing = client.get(f"{API}/users/me")
    _assert_error(missing, 401, "UNAUTHENTICATED")

    expired = create_token(uuid.uuid4(), "student", ACCESS, timedelta(seconds=-30))
    expired_response = client.get(
        f"{API}/users/me", headers={"Authorization": f"Bearer {expired}"}
    )
    _assert_error(expired_response, 401, "TOKEN_EXPIRED")

    invalid_response = client.get(
        f"{API}/users/me", headers={"Authorization": "Bearer not-a-jwt"}
    )
    _assert_error(invalid_response, 401, "TOKEN_INVALID")


def test_authorization_failure_for_a_student_on_an_admin_endpoint(client):
    account = register(client, email="forbidden@example.com")
    headers = authorization_for(client, account["email"])

    response = client.get(f"{API}/documents", headers=headers)

    _assert_error(response, 403, "FORBIDDEN")


def test_a_non_owner_gets_404_for_an_existing_session(client, db):
    _, _, session_id, _ = _student_session(client, db, "owner-errors@example.com")
    stranger = register(client, email="stranger-errors@example.com")
    stranger_headers = authorization_for(client, stranger["email"])

    response = client.get(f"{API}/sessions/{session_id}", headers=stranger_headers)

    _assert_error(response, 404, "NOT_FOUND")


def test_duplicate_registration_maps_the_unique_violation_to_409(client):
    register(client, email="duplicate@example.com")

    response = client.post(
        f"{API}/auth/register",
        json={"name": "Duplicate", "email": "duplicate@example.com", "password": PASSWORD},
    )

    _assert_error(response, 409, "CONFLICT")


def test_inactive_session_turn_is_rejected_with_session_not_active(client, db):
    _, headers, session_id, _ = _student_session(client, db, "inactive-errors@example.com")
    session = db.get(LearningSession, session_id)
    session.status = "abandoned"
    session.ended_at = datetime.now(UTC)
    db.commit()

    response = client.post(
        f"{API}/sessions/{session_id}/messages", headers=headers, json={"content": "Still there?"}
    )

    _assert_error(response, 409, "SESSION_NOT_ACTIVE")


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (None, 503, "LLM_UNAVAILABLE"),
        (LLMTimeoutError, 504, "LLM_TIMEOUT"),
    ],
)
def test_llm_failure_and_timeout_save_nothing(client, db, fake_gateway, error, status, code):
    _, headers, session_id, _ = _student_session(
        client, db, f"llm-errors-{status}@example.com"
    )
    if error is None:
        fake_gateway.fail_next("generate_reply")
    else:
        fake_gateway.fail_next("generate_reply", error)

    response = client.post(
        f"{API}/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "Will this be saved?"},
    )

    _assert_error(response, status, code)
    assert (
        db.scalar(select(func.count()).select_from(Message).where(Message.session_id == session_id))
        == 0
    )
    assert db.get(LearningSession, session_id).agent_state.get("turn_index", 0) == 0


class _StubRetriever:
    def __init__(self, status):
        self.status = status

    def retrieve(self, subject_id, query, topic_id=None):
        return [], self.status


@pytest.mark.parametrize("rag_status", ["error", "empty"])
def test_rag_failure_and_empty_retrieval_continue_with_a_status(
    client, db, monkeypatch, rag_status
):
    _, headers, session_id, _ = _student_session(
        client, db, f"rag-{rag_status}@example.com"
    )
    monkeypatch.setattr(client.app.state.agent, "retriever", _StubRetriever(rag_status))

    response = client.post(
        f"{API}/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "What should I notice first?"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["session_state"]["rag_status"] == rag_status
    assert response.json()["agent_message"]["content"]


def test_unsupported_file_type_returns_415(client, db):
    headers = _admin_headers(db)
    subject = _default_subject(db)

    response = client.post(
        f"{API}/documents",
        headers=headers,
        data={"subject_id": str(subject.id), "title": "Binary"},
        files={"file": ("payload.exe", b"MZ binary", "application/octet-stream")},
    )

    _assert_error(response, 415, "UNSUPPORTED_MEDIA_TYPE")


def test_oversized_upload_returns_413(client, db, monkeypatch):
    headers = _admin_headers(db)
    subject = _default_subject(db)
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)

    response = client.post(
        f"{API}/documents",
        headers=headers,
        data={"subject_id": str(subject.id), "title": "Too large"},
        files={"file": ("notes.txt", b"x", "text/plain")},
    )

    _assert_error(response, 413, "PAYLOAD_TOO_LARGE")


def test_vector_delete_failure_returns_502_and_keeps_the_document(client, db):
    headers = _admin_headers(db)
    subject = _default_subject(db)
    document = KnowledgeDocument(
        subject_id=subject.id,
        title="Indexed document",
        file_name="indexed.txt",
        content_hash=uuid.uuid4().hex * 2,
        status="indexed",
        uploaded_by=db.scalar(select(User.id).where(User.role == "admin")),
    )
    db.add(document)
    db.flush()
    db.add(
        DocumentChunk(
            document_id=document.id,
            content="A stored chunk.",
            chunk_index=0,
            embedding_reference=uuid.uuid4().hex,
        )
    )
    db.commit()

    class BrokenStore:
        def remove(self, *_args, **_kwargs):
            raise RuntimeError("vector backend is down")

    monkeypatch_retriever = type(
        "Retriever", (), {"store": BrokenStore(), "session_factory": None}
    )()
    client.app.state.agent.retriever = monkeypatch_retriever

    response = client.delete(f"{API}/documents/{document.id}", headers=headers)

    _assert_error(response, 502, "VECTOR_STORE_ERROR")
    assert db.get(KnowledgeDocument, document.id) is not None


@pytest.mark.parametrize("error", [RuntimeError("boom"), SQLAlchemyError("database down")])
def test_unexpected_and_database_errors_return_500_with_a_request_id(
    db, monkeypatch, error
):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    headers = {
        "Authorization": (
            "Bearer "
            + create_token(_seed_user(db).id, "student", ACCESS, timedelta(minutes=30))
        )
    }

    def explode(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(SessionService, "list", explode)

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get(f"{API}/sessions", headers=headers)

    _assert_error(response, 500, "INTERNAL_ERROR", expect_header=False)


def _seed_user(db):
    user = User(
        name="Error Student",
        email=f"error-student-{uuid.uuid4().hex}@example.com",
        password_hash=hash_password(PASSWORD),
        role="student",
    )
    db.add(user)
    db.flush()
    return user
