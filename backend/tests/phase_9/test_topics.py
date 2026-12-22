import uuid
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.agents.llm_gateway import FakeGateway
from app.agents.schemas import ExtractedTopic, TopicExtraction
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.learning_progress import LearningProgress
from app.models.learning_session import LearningSession
from app.models.subject import Subject
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks
from app.rag.ingestion import reindex_document
from app.rag.retriever import KnowledgeRetriever
from app.services.document_service import DocumentService
from tests.phase_1.conftest import register
from tests.phase_2.conftest import authorization_for
from tests.topic_helpers import make_indexed_topic

pytestmark = pytest.mark.phase9


def _cm_factory(db):
    @contextmanager
    def _factory():
        try:
            yield db
        finally:
            db.rollback()

    return _factory


@pytest.fixture
def sample_subject(db):
    subject = Subject(name=f"Topic test subject {uuid.uuid4().hex[:8]}")
    db.add(subject)
    db.flush()
    return subject


@pytest.fixture
def second_subject(db):
    subject = Subject(name=f"Second topic test subject {uuid.uuid4().hex[:8]}")
    db.add(subject)
    db.flush()
    return subject


@pytest.fixture
def sample_pdf_bytes():
    stream = b"BT /F1 12 Tf 100 700 Td (Hello PDF) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_id, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{object_id} 0 obj\n".encode())
        pdf.extend(body + b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def _document(db, subject, title, content_hash, status="indexed"):
    row = KnowledgeDocument(
        subject_id=subject.id,
        title=title,
        file_name=f"{title}.txt",
        content_hash=content_hash,
        status=status,
    )
    db.add(row)
    db.flush()
    return row


def _link(db, topic, chunk):
    db.execute(
        insert(topic_chunks)
        .values(topic_id=topic.id, chunk_id=chunk.id)
        .on_conflict_do_nothing()
    )


def test_topics_endpoint_requires_auth_and_respects_subject_ownership(client, db):
    owner = register(client, email="topic-owner@example.com")
    other = register(client, email="topic-other@example.com")
    subject = Subject(name="Private topic subject", owner_id=uuid.UUID(owner["id"]))
    db.add(subject)
    db.flush()
    topic = make_indexed_topic(db, subject, name="Cell processes")

    assert client.get(f"/api/v1/subjects/{subject.id}/topics").status_code == 401
    owner_response = client.get(
        f"/api/v1/subjects/{subject.id}/topics",
        headers=authorization_for(client, owner["email"]),
    )
    assert owner_response.status_code == 200
    assert [item["id"] for item in owner_response.json()] == [str(topic.id)]
    hidden = client.get(
        f"/api/v1/subjects/{subject.id}/topics",
        headers=authorization_for(client, other["email"]),
    )
    assert hidden.status_code == 404


def test_session_requires_one_valid_subject_topic_and_persists_it(client, db):
    account = register(client, email="topic-session@example.com")
    headers = authorization_for(client, account["email"])
    subject = Subject(name="Session topic subject")
    another_subject = Subject(name="Other session topic subject")
    db.add_all([subject, another_subject])
    db.flush()
    topic = make_indexed_topic(db, subject, name="Cell processes")
    foreign_topic = make_indexed_topic(db, another_subject, name="Cell processes")
    db.commit()

    assert client.post(
        "/api/v1/sessions", headers=headers, json={"subject_id": str(subject.id)}
    ).status_code == 400
    assert client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"subject_id": str(subject.id), "topic_id": str(topic.id), "topic_ids": [str(topic.id)]},
    ).status_code == 422
    response = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"subject_id": str(subject.id), "topic_id": str(topic.id)},
    )
    assert response.status_code == 201, response.text
    assert response.json()["topic_id"] == str(topic.id)
    assert response.json()["topic_name"] == topic.name
    assert client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"subject_id": str(subject.id), "topic_id": str(foreign_topic.id)},
    ).status_code == 404


@pytest.mark.parametrize("has_indexed_document", [False, True])
def test_general_session_is_allowed_when_subject_has_no_available_topics(
    client, db, has_indexed_document
):
    account = register(client, email=f"general-session-{uuid.uuid4().hex[:8]}@example.com")
    headers = authorization_for(client, account["email"])
    subject = Subject(name=f"General subject {uuid.uuid4().hex[:8]}")
    db.add(subject)
    db.flush()

    if has_indexed_document:
        document = _document(db, subject, "Indexed without topics", "9" * 64)
        db.add(DocumentChunk(document_id=document.id, content="Indexed course text", chunk_index=0))
        db.commit()

    payload = {"subject_id": str(subject.id)}
    if has_indexed_document:
        payload["topic_id"] = None
    response = client.post("/api/v1/sessions", headers=headers, json=payload)

    assert response.status_code == 201, response.text
    assert response.json()["topic_id"] is None
    assert response.json()["topic_name"] is None
    session = db.get(LearningSession, uuid.UUID(response.json()["id"]))
    assert session.topic_id is None
    progress = db.scalar(
        select(LearningProgress).where(
            LearningProgress.user_id == uuid.UUID(account["id"]),
            LearningProgress.subject_id == subject.id,
        )
    )
    assert progress is not None
    assert progress.topics_attempted == 0


def test_pdf_ingestion_merges_duplicate_topics_across_documents_and_deletion_cleans_support(
    db, sample_subject, sample_pdf_bytes
):
    store = MagicMock()
    gateway = FakeGateway()
    gateway.topic_queue.extend(
        [
            TopicExtraction(topics=[ExtractedTopic(name="Cell Biology", description="Cell structure", chunk_indices=[0])]),
            TopicExtraction(topics=[ExtractedTopic(name=" cell   biology ", description="Cell structure", chunk_indices=[0])]),
        ]
    )
    document_service = DocumentService(
        db,
        vector_store=store,
        session_factory=_cm_factory(db),
        gateway=gateway,
        sync_ingestion=True,
    )
    from app.models.user import User

    admin = User(
        name="Topic Admin",
        email=f"topic-admin-{uuid.uuid4().hex[:8]}@example.com",
        password_hash="unused",
        role="admin",
    )
    db.add(admin)
    db.flush()
    pdf_one = sample_pdf_bytes.replace(b"Hello PDF", b"Cell info")
    pdf_two = sample_pdf_bytes.replace(b"Hello PDF", b"Cell text")
    first = document_service.upload(admin, sample_subject.id, "Cell notes one", "one.pdf", pdf_one)
    second = document_service.upload(admin, sample_subject.id, "Cell notes two", "two.pdf", pdf_two)
    db.expire_all()

    topics = list(db.scalars(select(Topic).where(Topic.subject_id == sample_subject.id)))
    assert len(topics) == 1
    assert topics[0].name == "Cell Biology"
    assert db.scalar(select(Topic.id).where(Topic.normalized_name == "cell biology")) == topics[0].id
    assert db.scalar(
        select(func.count()).select_from(topic_chunks).where(topic_chunks.c.topic_id == topics[0].id)
    ) == 2
    assert len([name for name, _messages in gateway.calls if name == "extract_topics"]) == 2

    document_service.delete(admin, first.id)
    assert db.scalar(select(Topic.id).where(Topic.id == topics[0].id)) == topics[0].id
    document_service.delete(admin, second.id)
    assert db.scalar(select(Topic.id).where(Topic.id == topics[0].id)) is None


def test_reindex_replaces_topic_chunk_associations(db, sample_subject):
    document = _document(db, sample_subject, "Reindexed", "1" * 64)
    chunk = DocumentChunk(document_id=document.id, content="Original topic text", chunk_index=0)
    old_topic = Topic(
        subject_id=sample_subject.id,
        name="Old topic",
        normalized_name="old topic",
    )
    db.add_all([chunk, old_topic])
    db.flush()
    _link(db, old_topic, chunk)
    document.status = "processing"
    db.commit()

    gateway = FakeGateway()
    gateway.topic_queue.append(
        TopicExtraction(topics=[ExtractedTopic(name="Updated topic", chunk_indices=[0])])
    )
    store = MagicMock()
    reindex_document(str(document.id), _cm_factory(db), store, gateway)

    db.expire_all()
    topics = list(db.scalars(select(Topic).where(Topic.subject_id == sample_subject.id)))
    assert [topic.name for topic in topics] == ["Updated topic"]
    assert db.scalar(
        select(topic_chunks.c.topic_id).where(topic_chunks.c.chunk_id == chunk.id)
    ) == topics[0].id
    store.remove.assert_called_once_with(str(sample_subject.id), [chunk.vector_id])
    store.add.assert_called_once()


def test_retrieval_filters_by_subject_and_selected_topic_and_never_falls_back(
    db, sample_subject, second_subject
):
    first_doc = _document(db, sample_subject, "Topic one", "2" * 64)
    second_doc = _document(db, sample_subject, "Topic two", "3" * 64)
    foreign_doc = _document(db, second_subject, "Foreign subject", "4" * 64)
    first_chunk = DocumentChunk(document_id=first_doc.id, content="first topic content", chunk_index=0)
    second_chunk = DocumentChunk(document_id=second_doc.id, content="second topic content", chunk_index=0)
    foreign_chunk = DocumentChunk(document_id=foreign_doc.id, content="foreign subject content", chunk_index=0)
    first_topic = Topic(subject_id=sample_subject.id, name="First topic", normalized_name="first topic")
    second_topic = Topic(subject_id=sample_subject.id, name="Second topic", normalized_name="second topic")
    foreign_topic = Topic(subject_id=second_subject.id, name="First topic", normalized_name="first topic")
    db.add_all([first_chunk, second_chunk, foreign_chunk, first_topic, second_topic, foreign_topic])
    db.flush()
    _link(db, first_topic, first_chunk)
    _link(db, second_topic, second_chunk)
    _link(db, foreign_topic, foreign_chunk)
    db.commit()

    store = MagicMock()
    store.search.return_value = [
        (first_chunk.vector_id, 0.95),
        (second_chunk.vector_id, 0.90),
        (foreign_chunk.vector_id, 0.85),
    ]
    retriever = KnowledgeRetriever(store, _cm_factory(db), k=4, min_score=0.0)
    chunks, status = retriever.retrieve(
        str(sample_subject.id), "query", topic_id=str(first_topic.id)
    )
    assert status == "ok"
    assert [chunk.chunk_id for chunk in chunks] == [str(first_chunk.id)]

    store.search.reset_mock()
    chunks, status = retriever.retrieve(str(sample_subject.id), "query")
    assert chunks == []
    assert status == "empty"
    store.search.assert_not_called()
