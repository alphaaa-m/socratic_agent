"""Authorization matrix for every endpoint in Sec 18 (guide task 8.3.4).

The expected values encode the Sec 11.2 permission matrix *and* the documented
Phase 2 extension that lets a student create and manage custom subjects.  The
only deliberate deviation from the table is recorded here:
``POST /subjects`` is allowed for a student because the subject is private to
that student; changing or retiring a shared default still requires an admin.
"""

import copy
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from app.auth.jwt import ACCESS, REFRESH, create_token
from app.auth.passwords import hash_password
from app.models import (
    KnowledgeDocument,
    LearnerAssessment,
    LearnerProfile,
    LearningSession,
    Message,
    Subject,
    User,
)
from tests.topic_helpers import make_indexed_topic

PASSWORD = "Secret123"
_SHARED_HASH = hash_password(PASSWORD)
API = "/api/v1"


def _make_user(db, role):
    user = User(
        name=f"{role.title()} {uuid.uuid4().hex[:8]}",
        email=f"matrix-{uuid.uuid4().hex}@example.com",
        password_hash=_SHARED_HASH,
        role=role,
    )
    db.add(user)
    db.flush()
    db.add(LearnerProfile(user_id=user.id))
    db.flush()
    return user


def _subject(db, owner_id=None):
    subject = Subject(
        name=f"Matrix subject {uuid.uuid4().hex}", description="matrix", owner_id=owner_id
    )
    db.add(subject)
    db.flush()
    return subject


def _session(db, user, subject, **kwargs):
    session = LearningSession(
        user_id=user.id,
        subject_id=subject.id,
        status=kwargs.pop("status", "active"),
        agent_state=kwargs.pop("agent_state", {}),
        **kwargs,
    )
    db.add(session)
    db.flush()
    return session


def _access(user):
    return {"Authorization": f"Bearer {create_token(user.id, user.role, ACCESS, timedelta(minutes=30))}"}


@dataclass
class Matrix:
    student_headers: dict
    admin_headers: dict
    login_body: dict
    refresh_body: dict
    resource: dict = field(default_factory=dict)


@pytest.fixture
def matrix(client, db):
    student = _make_user(db, "student")
    admin = _make_user(db, "admin")

    default_subject = _subject(db)
    default_topic = make_indexed_topic(db, default_subject)
    student_subject = _subject(db, owner_id=student.id)
    empty_default = _subject(db)
    empty_student_subject = _subject(db, owner_id=student.id)

    student_session = _session(db, student, default_subject)
    student_summary_session = _session(
        db,
        student,
        default_subject,
        status="completed",
        ended_at=datetime.now(UTC),
        summary={"outcome": "unresolved", "overview": "Matrix summary.", "generated_by": "fallback"},
    )
    student_message_session = _session(db, student, default_subject)
    admin_message_session = _session(db, admin, default_subject)
    student_hint_session = _session(db, student, default_subject)
    admin_hint_session = _session(db, admin, default_subject)
    student_end_session = _session(db, student, default_subject)
    admin_end_session = _session(db, admin, default_subject)

    assessment_session = _session(db, student, default_subject)
    message = Message(
        session_id=assessment_session.id,
        sender="student",
        content="An answer.",
        message_type="response",
    )
    db.add(message)
    db.flush()
    assessment = LearnerAssessment(
        session_id=assessment_session.id,
        message_id=message.id,
        correctness_score=0.5,
        reasoning_score=0.5,
        confidence_score=0.5,
        difficulty_level=2,
    )
    db.add(assessment)
    db.flush()

    document = KnowledgeDocument(
        subject_id=default_subject.id,
        title="Matrix document",
        file_name="matrix.txt",
        content_hash=uuid.uuid4().hex * 2,
        status="indexed",
        uploaded_by=admin.id,
    )
    db.add(document)
    db.flush()

    # Tutoring read paths roll back their transaction before calling the agent, so
    # fixture rows must be committed; a flush-only fixture would be discarded.
    db.commit()

    refresh_token = create_token(student.id, student.role, REFRESH, timedelta(days=1))
    return Matrix(
        student_headers=_access(student),
        admin_headers=_access(admin),
        login_body={"email": student.email, "password": PASSWORD},
        refresh_body={"refresh_token": refresh_token},
        resource={
            "student_id": str(student.id),
            "default_subject": str(default_subject.id),
            "default_topic": str(default_topic.id),
            "student_subject": str(student_subject.id),
            "empty_default": str(empty_default.id),
            "empty_student_subject": str(empty_student_subject.id),
            "student_session": str(student_session.id),
            "student_summary_session": str(student_summary_session.id),
            "student_message_session": str(student_message_session.id),
            "admin_message_session": str(admin_message_session.id),
            "student_hint_session": str(student_hint_session.id),
            "admin_hint_session": str(admin_hint_session.id),
            "student_end_session": str(student_end_session.id),
            "admin_end_session": str(admin_end_session.id),
            "assessment_session": str(assessment_session.id),
            "student_assessment": str(assessment.id),
            "document": str(document.id),
        },
    )


@dataclass
class Case:
    method: str
    path: str
    anonymous: int | tuple
    student: int | tuple
    admin: int | tuple
    body: object = None
    data: object = None
    files: object = None


def _call(client, case, headers, body):
    kwargs = {}
    if headers is not None:
        kwargs["headers"] = headers
    if body is not None:
        kwargs["json"] = body
    if case.data is not None:
        kwargs["data"] = case.data
    if case.files is not None:
        kwargs["files"] = case.files
    return client.request(case.method, case.path, **kwargs)


def _expected(value):
    return value if isinstance(value, tuple) else (value,)


CASES = [
    Case("GET", f"{API}/health", 200, 200, 200),
    Case(
        "POST",
        f"{API}/auth/register",
        201,
        201,
        201,
        body=lambda _role: {
            "name": "Registered",
            "email": f"register-{uuid.uuid4().hex}@example.com",
            "password": PASSWORD,
        },
    ),
    Case("POST", f"{API}/auth/login", 200, 200, 200, body="login"),
    Case("POST", f"{API}/auth/refresh", 200, 200, 200, body="refresh"),
    Case("GET", f"{API}/users/me", 401, 200, 200),
    Case("PATCH", f"{API}/users/me", 401, 200, 200, body={"name": "Renamed"}),
    Case(
        "POST",
        f"{API}/users/me/password",
        401,
        204,
        204,
        body={"current_password": PASSWORD, "new_password": "NewSecret123"},
    ),
    Case("DELETE", f"{API}/users/me", 401, 204, 204),
    Case("GET", f"{API}/users/me/profile", 401, 200, 200),
    Case(
        "PATCH",
        f"{API}/users/me/profile",
        401,
        200,
        200,
        body={"learning_preferences": {"style": "examples"}},
    ),
    Case("GET", f"{API}/users", 401, 403, 200),
    Case(
        "PATCH",
        f"{API}/users/{{student_id}}",
        401,
        403,
        200,
        body={"is_active": True},
    ),
    Case("GET", f"{API}/subjects", 401, 200, 200),
    Case("GET", f"{API}/subjects/{{default_subject}}", 401, 200, 200),
    Case(
        "POST",
        f"{API}/subjects",
        401,
        201,
        201,
        body=lambda _role: {"name": f"Created {uuid.uuid4().hex}"},
    ),
    Case("PATCH", f"{API}/subjects/{{student_subject}}", 401, 200, 404,
         body={"description": "changed"}),
    Case("PATCH", f"{API}/subjects/{{default_subject}}", 401, 403, 200,
         body={"description": "changed"}),
    Case("DELETE", f"{API}/subjects/{{empty_student_subject}}", 401, 204, 404),
    Case("DELETE", f"{API}/subjects/{{empty_default}}", 401, 403, 204),
    Case("POST", f"{API}/sessions", 401, 201, 201,
         body={"subject_id": "DEFAULT_SUBJECT", "topic_id": "DEFAULT_TOPIC"}),
    Case("GET", f"{API}/sessions", 401, 200, 200),
    Case("GET", f"{API}/sessions/{{student_session}}", 401, 200, 404),
    Case("POST", f"{API}/sessions/{{student_end_session}}/end", 401, 200, 404),
    Case("GET", f"{API}/sessions/{{student_summary_session}}/summary", 401, 200, 404),
    Case("GET", f"{API}/sessions/{{student_message_session}}/messages", 401, 200, 404),
    Case("POST", f"{API}/sessions/{{student_message_session}}/messages", 401, 201, 404,
         body={"content": "My answer."}),
    Case("POST", f"{API}/sessions/{{student_hint_session}}/hints", 401, 201, 404),
    Case("POST", f"{API}/sessions/{{admin_hint_session}}/hints", 401, 404, 201),
    Case("GET", f"{API}/sessions/{{assessment_session}}/assessments", 401, 200, 404),
    Case("GET", f"{API}/assessments/{{student_assessment}}", 401, 200, 404),
    Case("GET", f"{API}/progress", 401, 200, 200),
    Case("GET", f"{API}/progress/{{default_subject}}", 401, 200, 200),
    Case("GET", f"{API}/documents", 401, 403, 200),
    Case("POST", f"{API}/documents", 401, 403, 503,
         data={"subject_id": "DEFAULT_SUBJECT", "title": "Upload"},
         files={"file": ("notes.txt", b"matrix upload", "text/plain")}),
    Case("GET", f"{API}/documents/{{document}}", 401, 403, 200),
    Case("DELETE", f"{API}/documents/{{document}}", 401, 403, 204),
    Case("POST", f"{API}/documents/{{document}}/reindex", 401, 403, 503),
    Case("GET", f"{API}/documents/{{document}}/chunks", 401, 403, 200),
    Case("POST", f"{API}/documents/search", 401, 403, 200,
         body=lambda _role: {"subject_id": "DEFAULT_SUBJECT", "query": "anything"}),
]


def _resolve(value, matrix):
    if callable(value):
        value = value(None)
    if isinstance(value, dict):
        value = _deep_replace(value, matrix)
    if isinstance(value, str) and value in {"login", "refresh"}:
        return matrix.login_body if value == "login" else matrix.refresh_body
    return value


def _deep_replace(value, matrix):
    if isinstance(value, dict):
        return {key: _deep_replace(item, matrix) for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_replace(item, matrix) for item in value]
    if isinstance(value, str):
        for key, replacement in matrix.resource.items():
            if value == key:
                return replacement
        value = value.replace("DEFAULT_SUBJECT", matrix.resource["default_subject"])
        value = value.replace("DEFAULT_TOPIC", matrix.resource["default_topic"])
    return value


@pytest.mark.parametrize(
    "case",
    CASES,
    ids=[f"{case.method}-{case.path.replace(API, '')}" for case in CASES],
)
def test_every_endpoint_enforces_the_permission_matrix(client, matrix, case):
    path = case.path.format(**matrix.resource)
    case = Case(
        method=case.method,
        path=path,
        anonymous=case.anonymous,
        student=case.student,
        admin=case.admin,
        body=_resolve(case.body, matrix),
        data=_resolve(copy.deepcopy(case.data), matrix),
        files=copy.deepcopy(case.files),
    )

    for role, headers, expected in (
        ("anonymous", None, case.anonymous),
        ("student", matrix.student_headers, case.student),
        ("admin", matrix.admin_headers, case.admin),
    ):
        body = _resolve(case.body, matrix) if callable(case.body) else copy.deepcopy(case.body)
        # Registration needs a fresh email for each of the three calls.
        if case.path.endswith("/auth/register"):
            body = {
                "name": "Registered",
                "email": f"register-{uuid.uuid4().hex}@example.com",
                "password": PASSWORD,
            }
        response = _call(client, case, headers, body)
        assert response.status_code in _expected(expected), (
            f"{role} {case.method} {path}: {response.status_code} != {expected}\n{response.text}"
        )
        if response.status_code in {401, 403, 404, 409, 413, 415, 429, 503, 504}:
            error = response.json()["error"]
            assert error["request_id"]
            assert error["code"]


def test_documented_custom_subject_extension_is_student_scoped(client, matrix):
    """Sec 11.2 says admin-only, but Phase 2 deliberately allows private subjects."""
    created = client.post(
        f"{API}/subjects",
        headers=matrix.student_headers,
        json={"name": "Student private topic"},
    )
    assert created.status_code == 201
    assert created.json()["owner_id"] == matrix.resource["student_id"]
    assert created.json()["is_default"] is False
