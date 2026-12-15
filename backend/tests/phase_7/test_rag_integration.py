"""Phase 7 integration tests: ingestion, retriever, document service, and API."""

import uuid
from contextlib import contextmanager
from threading import Event, Thread
from unittest.mock import MagicMock

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import sessionmaker

from app.agents.llm_gateway import FakeGateway
from app.core.exceptions import ConflictError, NotFoundError
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.learning_session import LearningSession
from app.models.message import Message
from app.models.subject import Subject
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks
from app.models.user import User
from app.rag.ingestion import ingest_document
from app.rag.retriever import KnowledgeRetriever, NullRetriever, UnavailableRetriever
from app.services.document_service import (
    DocumentService,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    _sha256,
    _validate_extension,
    _validate_magic_bytes,
    _validate_size,
)
from tests.topic_helpers import make_indexed_topic


def _cm_factory(db):
    """Wrap the test session like an independent read session."""
    @contextmanager
    def _factory():
        try:
            yield db
        finally:
            db.rollback()
    return _factory


# ==========================================================================
# Ingestion tests
# ==========================================================================
class TestIngestion:
    def test_ingestion_pending_processing_indexed(self, db, sample_subject, fake_embeddings, tmp_path):
        """Status pending → processing → indexed.  Chunk rows have vector_id and embedding_reference."""
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        content = b"This is a test document about machine learning. " * 30

        doc = KnowledgeDocument(
            subject_id=sample_subject.id, title="ML Intro", file_name="test.txt",
            content_hash=_sha256(content), status="pending",
        )
        db.add(doc)
        db.commit()

        ingest_document(
            str(doc.id),
            content,
            "txt",
            _cm_factory(db),
            store,
            gateway=FakeGateway(),
            chunk_size=800,
            chunk_overlap=120,
        )

        db.expire_all()
        doc = db.get(KnowledgeDocument, doc.id)
        assert doc.status == "indexed"

        chunks = list(db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc.id)))
        assert len(chunks) > 0
        for c in chunks:
            assert c.vector_id is not None
            assert c.embedding_reference == str(c.vector_id)

        results = store.search(str(sample_subject.id), "machine learning", k=4)
        assert len(results) > 0

    def test_ingestion_failure_rollback(self, db, sample_subject, fake_embeddings, tmp_path):
        """Empty content → status=failed with error_message.  No vectors left."""
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        doc = KnowledgeDocument(
            subject_id=sample_subject.id, title="Bad Doc", file_name="bad.txt",
            content_hash="a" * 64, status="pending",
        )
        db.add(doc)
        db.commit()

        ingest_document(str(doc.id), b"", "txt", _cm_factory(db), store, gateway=FakeGateway())

        db.expire_all()
        doc = db.get(KnowledgeDocument, doc.id)
        assert doc.status == "failed"
        assert doc.error_message is not None

    def test_topic_extraction_failure_reports_pipeline_stage(
        self, db, sample_subject, fake_embeddings, tmp_path, caplog
    ):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        doc = KnowledgeDocument(
            subject_id=sample_subject.id,
            title="Topic Failure",
            file_name="topic.txt",
            content_hash="f" * 64,
            status="pending",
        )
        db.add(doc)
        db.commit()
        gateway = FakeGateway()
        gateway.fail_next("extract_topics")

        ingest_document(
            str(doc.id),
            b"A valid document about photosynthesis and chlorophyll. " * 20,
            "txt",
            _cm_factory(db),
            store,
            gateway=gateway,
        )

        db.expire_all()
        failed_doc = db.get(KnowledgeDocument, doc.id)
        assert failed_doc.status == "failed"
        assert failed_doc.error_message == "Topic extraction failed (LLM_UNAVAILABLE)."
        assert "stage=topic extraction" in caplog.text
        assert "error_code=LLM_UNAVAILABLE" in caplog.text
        assert store.search(str(sample_subject.id), "photosynthesis", k=4) == []

    def test_ingestion_failure_after_vector_add_removes_vectors(
        self, db, sample_subject, fake_embeddings, tmp_path
    ):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        content = b"Some valid content that will be indexed. " * 20
        doc = KnowledgeDocument(
            subject_id=sample_subject.id,
            title="Late Failure",
            file_name="late.txt",
            content_hash="d" * 64,
            status="pending",
        )
        db.add(doc)
        db.commit()
        add = store.add

        def add_then_fail(subject_id, vector_ids, texts):
            add(subject_id, vector_ids, texts)
            raise RuntimeError("failed after add")

        store.add = add_then_fail
        ingest_document(str(doc.id), content, "txt", _cm_factory(db), store, gateway=FakeGateway())

        db.expire_all()
        assert db.get(KnowledgeDocument, doc.id).status == "failed"
        assert store.search(str(sample_subject.id), "valid content", k=4) == []


# ==========================================================================
# Retriever tests
# ==========================================================================
class TestRetriever:
    def test_returns_chunks_above_threshold(self, db, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        doc = KnowledgeDocument(
            subject_id=sample_subject.id, title="Test Doc", file_name="test.txt",
            content_hash="b" * 64, status="indexed",
        )
        db.add(doc)
        db.flush()
        topic = make_indexed_topic(db, sample_subject, name="Photosynthesis")

        chunk = DocumentChunk(document_id=doc.id, content="Photosynthesis converts light energy", chunk_index=0)
        db.add(chunk)
        db.flush()
        db.execute(topic_chunks.insert().values(topic_id=topic.id, chunk_id=chunk.id))
        db.commit()

        store.add(str(sample_subject.id), [chunk.vector_id], [chunk.content])

        retriever = KnowledgeRetriever(store=store, session_factory=_cm_factory(db), k=4, min_score=-1.0)
        chunks, status = retriever.retrieve(str(sample_subject.id), "Photosynthesis converts light energy", str(topic.id))
        assert status == "ok"
        assert len(chunks) >= 1
        assert chunks[0].content == chunk.content

    def test_empty_result_gives_empty_status(self, db, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        retriever = KnowledgeRetriever(store=store, session_factory=_cm_factory(db), k=4, min_score=0.35)
        chunks, status = retriever.retrieve(str(sample_subject.id), "something")
        assert status == "empty"
        assert chunks == []

    def test_below_threshold_chunks_are_filtered(
        self, db, sample_subject, fake_embeddings, tmp_path
    ):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        doc = KnowledgeDocument(
            subject_id=sample_subject.id,
            title="Low Score",
            file_name="low.txt",
            content_hash="e" * 64,
            status="indexed",
        )
        db.add(doc)
        db.flush()
        chunk = DocumentChunk(document_id=doc.id, content="Same text", chunk_index=0)
        db.add(chunk)
        db.flush()
        db.commit()
        store.add(str(sample_subject.id), [chunk.vector_id], [chunk.content])

        retriever = KnowledgeRetriever(
            store=store, session_factory=_cm_factory(db), k=4, min_score=1.01
        )
        topic = make_indexed_topic(db, sample_subject, name="Same text")
        db.execute(topic_chunks.insert().values(topic_id=topic.id, chunk_id=chunk.id))
        db.commit()
        chunks, status = retriever.retrieve(str(sample_subject.id), "Same text", str(topic.id))
        assert chunks == []
        assert status == "empty"

    def test_index_error_gives_error_without_raising(self, db, sample_subject):
        mock_store = MagicMock()
        mock_store.search.side_effect = RuntimeError("FAISS crash")
        retriever = KnowledgeRetriever(store=mock_store, session_factory=_cm_factory(db), k=4, min_score=0.35)
        chunks, status = retriever.retrieve(str(sample_subject.id), "something", str(uuid.uuid4()))
        assert status == "error"
        assert chunks == []

    def test_orphan_vectors_ignored(self, db, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        store.add(str(sample_subject.id), [999999], ["orphan text"])
        retriever = KnowledgeRetriever(store=store, session_factory=_cm_factory(db), k=4, min_score=-1.0)
        _chunks, status = retriever.retrieve(str(sample_subject.id), "orphan text", str(uuid.uuid4()))
        assert status == "empty"

    def test_null_retriever(self):
        r = NullRetriever()
        chunks, status = r.retrieve("any", "any")
        assert chunks == []
        assert status == "off"

    def test_unavailable_retriever_reports_error_without_raising(self):
        retriever = UnavailableRetriever()
        chunks, status = retriever.retrieve("any", "any")
        assert chunks == []
        assert status == "error"
        assert retriever.health() is False


# ==========================================================================
# File validation tests
# ==========================================================================
class TestFileValidation:
    def test_valid_extensions(self):
        assert _validate_extension("test.pdf") == "pdf"
        assert _validate_extension("test.txt") == "txt"
        assert _validate_extension("test.md") == "md"

    def test_invalid_extension_415(self):
        with pytest.raises(UnsupportedMediaTypeError):
            _validate_extension("test.exe")

    def test_size_ok(self):
        _validate_size(b"x" * 1000, 10)

    def test_size_too_large_413(self):
        with pytest.raises(PayloadTooLargeError):
            _validate_size(b"x" * (11 * 1024 * 1024), 10)

    def test_binary_txt_rejected(self):
        with pytest.raises(UnsupportedMediaTypeError, match="binary"):
            _validate_magic_bytes(bytes(range(256)), "txt")

    def test_valid_pdf_magic(self):
        _validate_magic_bytes(b"%PDF-1.4 ...", "pdf")

    def test_invalid_pdf_magic(self):
        with pytest.raises(UnsupportedMediaTypeError, match="valid PDF"):
            _validate_magic_bytes(b"NOT A PDF", "pdf")


# ==========================================================================
# Document service tests
# ==========================================================================
class TestDocumentService:
    @pytest.fixture
    def admin_user(self, db):
        u = User(
            name="Admin Test", email=f"admin-{uuid.uuid4().hex[:8]}@test.com",
            password_hash="$argon2id$v=19$m=65536,t=3,p=4$testsalt$testhash", role="admin",
        )
        db.add(u)
        db.flush()
        return u

    def _svc(self, db, store):
        from app.agents.llm_gateway import FakeGateway

        return DocumentService(
            db, vector_store=store, session_factory=_cm_factory(db),
            settings=MagicMock(max_upload_mb=10, rag_chunk_size=800, rag_chunk_overlap=120),
            sync_ingestion=True,
            gateway=FakeGateway(),
        )

    def test_duplicate_upload_409(self, db, admin_user, sample_subject, sample_txt_bytes, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        svc = self._svc(db, store)
        svc.upload(admin_user, sample_subject.id, "Doc 1", "test.txt", sample_txt_bytes)
        with pytest.raises(ConflictError):
            svc.upload(admin_user, sample_subject.id, "Doc 2", "test2.txt", sample_txt_bytes)

    def test_list_documents(self, db, admin_user, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        svc = self._svc(db, store)
        svc.upload(admin_user, sample_subject.id, "Doc A", "a.txt", b"content A " * 20)
        svc.upload(admin_user, sample_subject.id, "Doc B", "b.txt", b"content B " * 20)
        page = svc.list(admin_user, limit=10, offset=0)
        assert page.total >= 2

    def test_get_document(self, db, admin_user, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        svc = self._svc(db, store)
        resp = svc.upload(admin_user, sample_subject.id, "My Doc", "my.txt", b"My content " * 20)
        assert svc.get(admin_user, resp.id).title == "My Doc"

    def test_get_nonexistent_404(self, db, admin_user):
        svc = DocumentService(db)
        with pytest.raises(NotFoundError):
            svc.get(admin_user, uuid.uuid4())

    def test_search_releases_authorization_transaction_before_embedding(
        self, db, admin_user, sample_subject
    ):
        store = MagicMock()

        def search_without_transaction(*_args, **_kwargs):
            assert not db.in_transaction()
            return []

        store.search.side_effect = search_without_transaction
        service = DocumentService(db, vector_store=store)
        assert service.search(admin_user, sample_subject.id, "query") == []
        store.search.assert_called_once()

    def test_upload_rejects_subject_owned_by_another_user(
        self, db, admin_user, fake_embeddings, tmp_path
    ):
        from app.rag.vector_store_faiss import FaissVectorStore

        other = User(
            name="Other User",
            email=f"other-{uuid.uuid4().hex[:8]}@test.com",
            password_hash="not-used",
            role="student",
        )
        db.add(other)
        db.flush()
        private_subject = Subject(name=f"Private-{uuid.uuid4().hex[:8]}", owner_id=other.id)
        db.add(private_subject)
        db.flush()
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        service = self._svc(db, store)
        with pytest.raises(NotFoundError):
            service.upload(
                admin_user,
                private_subject.id,
                "Private document",
                "private.txt",
                b"private content",
            )

    def test_upload_rejects_mime_mismatch(
        self, db, admin_user, sample_subject, fake_embeddings, tmp_path
    ):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        service = self._svc(db, store)
        with pytest.raises(UnsupportedMediaTypeError):
            service.upload(
                admin_user,
                sample_subject.id,
                "Mismatched PDF",
                "wrong.pdf",
                b"%PDF-1.4 test",
                content_type="text/plain",
            )

    def test_delete_removes_vectors_and_rows(self, db, admin_user, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        content = b"deletable content about biology " * 30
        svc = self._svc(db, store)
        resp = svc.upload(admin_user, sample_subject.id, "Delete Me", "del.txt", content)
        db.expire_all()
        assert db.get(KnowledgeDocument, resp.id).status == "indexed"
        svc.delete(admin_user, resp.id)
        assert db.get(KnowledgeDocument, resp.id) is None
        assert store.search(str(sample_subject.id), "biology", k=4) == []

    @pytest.mark.parametrize("status", ["processing", "failed", "indexed"])
    def test_delete_removes_documents_in_any_ingestion_status(
        self, db, admin_user, sample_subject, status
    ):
        document = KnowledgeDocument(
            subject_id=sample_subject.id,
            title=f"Delete {status}",
            file_name="delete.txt",
            content_hash=uuid.uuid4().hex * 2,
            status=status,
        )
        db.add(document)
        db.flush()
        chunk = DocumentChunk(
            document_id=document.id,
            content="This chunk has an associated vector.",
            chunk_index=0,
        )
        db.add(chunk)
        db.commit()
        document_id = document.id
        vector_id = chunk.vector_id
        store = MagicMock()
        service = DocumentService(
            db,
            vector_store=store,
            session_factory=_cm_factory(db),
        )

        service.delete(admin_user, document_id)

        assert db.get(KnowledgeDocument, document_id) is None
        assert db.scalar(
            select(func.count()).select_from(DocumentChunk).where(
                DocumentChunk.document_id == document_id
            )
        ) == 0
        store.remove.assert_called_once_with(str(sample_subject.id), [vector_id])

    def test_delete_preserves_shared_and_session_referenced_topics(
        self, db, admin_user, sample_subject
    ):
        shared = make_indexed_topic(db, sample_subject, name="Shared deletion topic")
        session_only = Topic(
            subject_id=sample_subject.id,
            name="Session history topic",
            normalized_name="session history topic",
        )
        document = KnowledgeDocument(
            subject_id=sample_subject.id,
            title="Topic source",
            file_name="source.txt",
            content_hash=uuid.uuid4().hex * 2,
            status="failed",
        )
        db.add_all([session_only, document])
        db.flush()
        chunk = DocumentChunk(document_id=document.id, content="Topic material", chunk_index=0)
        db.add(chunk)
        db.flush()
        db.execute(topic_chunks.insert().values(topic_id=session_only.id, chunk_id=chunk.id))
        db.add(
            LearningSession(
                user_id=admin_user.id,
                subject_id=sample_subject.id,
                topic_id=session_only.id,
                status="active",
            )
        )
        db.commit()
        document_id = document.id
        shared_id = shared.id
        session_topic_id = session_only.id

        DocumentService(db, vector_store=MagicMock()).delete(admin_user, document_id)

        assert db.get(Topic, shared_id) is not None
        assert db.get(Topic, session_topic_id) is not None

    @pytest.mark.parametrize("blocked_stage", ["topic extraction", "vector add"])
    def test_concurrent_delete_cannot_be_undone_by_ingestion(
        self, engine, fake_embeddings, tmp_path, blocked_stage
    ):
        """Deletion and the final index mutation are ordered safely with ingestion."""
        SessionFactory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        admin_id = uuid.uuid4()
        subject_id = uuid.uuid4()
        content = b"Photosynthesis chlorophyll sunlight plant biology. " * 30
        with SessionFactory() as setup_db:
            admin = User(
                id=admin_id,
                name="Concurrent Delete Admin",
                email=f"concurrent-{uuid.uuid4().hex}@example.test",
                password_hash="unused-test-hash",
                role="admin",
            )
            subject = Subject(
                id=subject_id,
                name=f"Concurrent Delete {uuid.uuid4().hex[:8]}",
                owner=admin,
            )
            document = KnowledgeDocument(
                subject=subject,
                title="In-flight document",
                file_name="in-flight.txt",
                content_hash=_sha256(content),
                status="pending",
                uploaded_by=admin.id,
            )
            setup_db.add_all([admin, subject, document])
            setup_db.commit()
            document_id = str(document.id)

        extraction_started = Event()
        allow_extraction_to_finish = Event()
        deletion_started = Event()
        deletion_finished = Event()
        errors = []

        class BlockingGateway(FakeGateway):
            def extract_topics(self, chunks):
                if blocked_stage == "topic extraction":
                    extraction_started.set()
                    if not allow_extraction_to_finish.wait(timeout=10):
                        raise TimeoutError("test did not release topic extraction")
                return super().extract_topics(chunks)

        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "concurrent-faiss"), fake_embeddings, dim=384)
        gateway = BlockingGateway()
        if blocked_stage == "vector add":
            original_add = store.add

            def blocked_add(subject_id, vector_ids, texts):
                extraction_started.set()
                if not allow_extraction_to_finish.wait(timeout=10):
                    raise TimeoutError("test did not release vector add")
                original_add(subject_id, vector_ids, texts)

            store.add = blocked_add

        def run_ingestion():
            try:
                ingest_document(
                    document_id,
                    content,
                    "txt",
                    SessionFactory,
                    store,
                    gateway=gateway,
                )
            except Exception as error:  # noqa: BLE001 - surfaced by assertion below
                errors.append(error)

        def run_delete():
            try:
                with SessionFactory() as delete_db:
                    user = delete_db.get(User, admin_id)
                    DocumentService(
                        delete_db,
                        vector_store=store,
                        session_factory=SessionFactory,
                    ).delete(user, document_id)
            except Exception as error:  # noqa: BLE001 - surfaced by assertion below
                errors.append(error)
            finally:
                deletion_finished.set()

        ingest_thread = Thread(target=run_ingestion)
        delete_thread = Thread(target=lambda: (deletion_started.set(), run_delete()))
        try:
            ingest_thread.start()
            assert extraction_started.wait(timeout=10)
            delete_thread.start()
            assert deletion_started.wait(timeout=5)
            if blocked_stage == "topic extraction":
                assert deletion_finished.wait(timeout=5)
            else:
                assert not deletion_finished.wait(timeout=0.1)
            allow_extraction_to_finish.set()
            ingest_thread.join(timeout=10)
            delete_thread.join(timeout=10)
            assert not ingest_thread.is_alive()
            assert not delete_thread.is_alive()
            assert errors == []

            with SessionFactory() as verify_db:
                assert verify_db.get(KnowledgeDocument, uuid.UUID(document_id)) is None
                assert verify_db.scalar(
                    select(func.count()).select_from(DocumentChunk).where(
                        DocumentChunk.document_id == uuid.UUID(document_id)
                    )
                ) == 0
                assert verify_db.scalar(
                    select(func.count()).select_from(Topic).where(
                        Topic.subject_id == subject_id
                    )
                ) == 0
            index = store._indexes.get(str(subject_id))
            assert index is None or index.ntotal == 0
        finally:
            allow_extraction_to_finish.set()
            ingest_thread.join(timeout=10)
            delete_thread.join(timeout=10)
            with SessionFactory() as cleanup_db:
                cleanup_db.execute(
                    delete(KnowledgeDocument).where(KnowledgeDocument.id == uuid.UUID(document_id))
                )
                cleanup_db.execute(delete(Subject).where(Subject.id == subject_id))
                cleanup_db.execute(delete(User).where(User.id == admin_id))
                cleanup_db.commit()

    def test_delete_vector_failure_502(self, db, admin_user, sample_subject, fake_embeddings, tmp_path):
        """If index removal fails: 502 and the row still exists."""
        from app.rag.vector_store_faiss import FaissVectorStore
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        content = b"some content for vector failure test " * 30
        svc = self._svc(db, store)
        resp = svc.upload(admin_user, sample_subject.id, "VecFail", "vf.txt", content)
        db.expire_all()

        # Sabotage the store
        store.remove = MagicMock(side_effect=RuntimeError("disk error"))
        from app.core.exceptions import AppError
        with pytest.raises(AppError, match="Vector store removal failed"):
            svc.delete(admin_user, resp.id)
        # Row should still exist
        assert db.get(KnowledgeDocument, resp.id) is not None

    def test_reindex_idempotent(self, db, admin_user, sample_subject, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore
        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        content = b"reindex test content " * 30
        svc = self._svc(db, store)
        resp = svc.upload(admin_user, sample_subject.id, "Reindex Me", "re.txt", content)
        db.expire_all()
        chunks_before = list(
            db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == resp.id))
        )
        index_size_before = store._indexes[str(sample_subject.id)].ntotal
        # Reindex
        svc.reindex(admin_user, resp.id)
        db.expire_all()
        doc = db.get(KnowledgeDocument, resp.id)
        assert doc is not None
        assert doc.status == "indexed"
        chunks_after = list(
            db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == resp.id))
        )
        assert len(chunks_after) == len(chunks_before)
        assert store._indexes[str(sample_subject.id)].ntotal == index_size_before


# ==========================================================================
# Agent integration test
# ==========================================================================
class TestAgentIntegration:
    def test_rag_enabled_false_uses_null_retriever(self):
        from app.agents.factory import build_agent
        from app.rag.retriever import NullRetriever

        settings = MagicMock()
        settings.rag_enabled = False
        settings.llm_provider = "fake"
        settings.llm_temperature = 0.3
        settings.llm_timeout_seconds = 30
        settings.llm_max_retries = 2
        settings.allow_final_reveal = False
        agent = build_agent(settings)
        assert isinstance(agent.retriever, NullRetriever)

    def test_agent_turn_with_rag(self, db, sample_subject, fake_embeddings, tmp_path):
        """Chunks in prompt, retrieved_chunk_ids saved, doesn't crash."""
        from app.agents.factory import build_agent
        from app.agents.llm_gateway import FakeGateway
        from app.agents.schemas import AgentState, AgentTurnInput, ProfileSnapshot
        from app.rag.retriever import KnowledgeRetriever
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        doc = KnowledgeDocument(
            subject_id=sample_subject.id, title="RAG Test Doc", file_name="rag.txt",
            content_hash="c" * 64, status="indexed",
        )
        db.add(doc)
        db.flush()
        chunk = DocumentChunk(
            document_id=doc.id, content="The mitochondria is the powerhouse of the cell.", chunk_index=0,
        )
        db.add(chunk)
        topic = Topic(
            subject_id=sample_subject.id,
            name="Cellular energy",
            normalized_name="cellular energy",
        )
        db.add(topic)
        db.flush()
        db.execute(topic_chunks.insert().values(topic_id=topic.id, chunk_id=chunk.id))
        db.commit()
        store.add(str(sample_subject.id), [chunk.vector_id], [chunk.content])

        retriever = KnowledgeRetriever(store=store, session_factory=_cm_factory(db), k=4, min_score=-1.0)
        settings = MagicMock(
            rag_enabled=True, llm_provider="fake", llm_temperature=0.3,
            llm_timeout_seconds=30, llm_max_retries=2, allow_final_reveal=False,
        )
        gateway = FakeGateway()
        agent = build_agent(settings, gateway=gateway, retriever=retriever)
        turn = AgentTurnInput(
            kind="question", student_message="What is the mitochondria?",
            subject_id=str(sample_subject.id), subject_name=sample_subject.name,
            topic_id=str(topic.id), topic_name=topic.name,
            subject_description=sample_subject.description,
            profile=ProfileSnapshot(current_level="beginner", level_score=0.3, assessment_count=0),
            state=AgentState(), history=[], is_first_turn=True,
        )
        out = agent.handle_turn(turn)
        assert out.rag_status in ("ok", "empty")
        assert [item.chunk_id for item in out.retrieved] == [str(chunk.id)]
        tutor_messages = next(messages for name, messages in gateway.calls if name == "generate_reply")
        assert any(
            "The mitochondria is the powerhouse of the cell." in str(message.content)
            and "<reference_material>" in str(message.content)
            for message in tutor_messages
        )

        response_turn = turn.model_copy(
            update={
                "kind": "response",
                "student_message": "It produces energy.",
                "is_first_turn": False,
                "state": out.new_state,
            }
        )
        agent.handle_turn(response_turn)
        eval_messages = next(messages for name, messages in gateway.calls if name == "evaluate")
        assert "The mitochondria is the powerhouse of the cell." in eval_messages[0].content

    def test_agent_continues_when_injected_retriever_raises(self, sample_subject):
        from app.agents.factory import build_agent
        from app.agents.llm_gateway import FakeGateway
        from app.agents.schemas import AgentState, AgentTurnInput, ProfileSnapshot

        settings = MagicMock(
            rag_enabled=True,
            llm_provider="fake",
            llm_temperature=0.3,
            llm_timeout_seconds=30,
            llm_max_retries=2,
            allow_final_reveal=False,
        )
        retriever = MagicMock()
        retriever.retrieve.side_effect = RuntimeError("index unavailable")
        gateway = FakeGateway()
        agent = build_agent(settings, gateway=gateway, retriever=retriever)
        turn = AgentTurnInput(
            kind="question",
            student_message="What is photosynthesis?",
            subject_id=str(sample_subject.id),
            subject_name=sample_subject.name,
            subject_description=sample_subject.description,
            profile=ProfileSnapshot(current_level="beginner", level_score=0.3, assessment_count=0),
            state=AgentState(),
            history=[],
            is_first_turn=True,
        )

        output = agent.handle_turn(turn)

        assert output.rag_status == "error"
        assert output.retrieved == []
        assert any(name == "generate_reply" for name, _messages in gateway.calls)

    def test_tutoring_turn_persists_retrieved_chunk_ids(
        self, client, db, sample_subject, fake_embeddings, tmp_path, fake_gateway
    ):
        from app.agents.factory import build_agent
        from app.rag.retriever import KnowledgeRetriever
        from app.rag.vector_store_faiss import FaissVectorStore
        from tests.phase_1.conftest import register
        from tests.phase_2.conftest import authorization_for

        account = register(client, email=f"rag-{uuid.uuid4().hex[:8]}@test.com")
        headers = authorization_for(client, account["email"])
        topic = make_indexed_topic(db, sample_subject, name="Mitochondria")
        session_response = client.post(
            "/api/v1/sessions",
            headers=headers,
            json={"subject_id": str(sample_subject.id), "topic_id": str(topic.id)},
        )
        assert session_response.status_code == 201

        document = KnowledgeDocument(
            subject_id=sample_subject.id,
            title="Stored RAG Document",
            file_name="stored.txt",
            content_hash="f" * 64,
            status="indexed",
        )
        db.add(document)
        db.flush()
        chunk = DocumentChunk(
            document_id=document.id,
            content="Mitochondria generate most of the energy used by a cell.",
            chunk_index=0,
        )
        db.add(chunk)
        db.flush()
        db.execute(topic_chunks.insert().values(topic_id=topic.id, chunk_id=chunk.id))
        db.commit()

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        store.add(str(sample_subject.id), [chunk.vector_id], [chunk.content])
        retriever = KnowledgeRetriever(store, _cm_factory(db), k=4, min_score=-1.0)
        settings = MagicMock(
            rag_enabled=True,
            llm_provider="fake",
            llm_temperature=0.3,
            llm_timeout_seconds=30,
            llm_max_retries=2,
            allow_final_reveal=False,
        )
        client.app.state.agent = build_agent(settings, gateway=fake_gateway, retriever=retriever)

        response = client.post(
            f"/api/v1/sessions/{session_response.json()['id']}/messages",
            headers=headers,
            json={"content": "What do mitochondria do?"},
        )
        assert response.status_code == 201, response.text
        agent_message = db.get(Message, response.json()["agent_message"]["id"])
        assert agent_message.retrieved_chunk_ids == [str(chunk.id)]


# ==========================================================================
# API authorization tests
# ==========================================================================
class TestDocumentsAPI:
    @pytest.fixture
    def admin_token(self, client, db):
        from app.auth.passwords import hash_password
        u = User(
            name="API Admin", email=f"apiadmin-{uuid.uuid4().hex[:8]}@test.com",
            password_hash=hash_password("Admin123!@#"), role="admin",
        )
        db.add(u)
        db.flush()
        resp = client.post("/api/v1/auth/login", json={"email": u.email, "password": "Admin123!@#"})
        return resp.json()["access_token"]

    @pytest.fixture
    def student_token(self, client, db):
        from app.auth.passwords import hash_password
        u = User(
            name="API Student", email=f"apistudent-{uuid.uuid4().hex[:8]}@test.com",
            password_hash=hash_password("Student123!@#"), role="student",
        )
        db.add(u)
        db.flush()
        resp = client.post("/api/v1/auth/login", json={"email": u.email, "password": "Student123!@#"})
        return resp.json()["access_token"]

    def test_students_get_403(self, client, student_token):
        r = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {student_token}"})
        assert r.status_code == 403

    def test_admin_can_list(self, client, admin_token):
        r = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert "items" in r.json()

    @pytest.mark.parametrize("status", ["processing", "failed", "indexed"])
    def test_admin_can_delete_document_in_any_status(
        self, client, admin_token, db, sample_subject, status
    ):
        document = KnowledgeDocument(
            subject_id=sample_subject.id,
            title=f"Delete {status}",
            file_name="delete.txt",
            content_hash=uuid.uuid4().hex * 2,
            status=status,
        )
        db.add(document)
        db.commit()

        response = client.delete(
            f"/api/v1/documents/{document.id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

        assert response.status_code == 204, response.text
        assert db.get(KnowledgeDocument, document.id) is None

    def test_search_endpoint_works(self, client, admin_token, db):
        subj = Subject(name=f"SearchSubject-{uuid.uuid4().hex[:8]}")
        db.add(subj)
        db.flush()
        r = client.post(
            "/api/v1/documents/search",
            json={"subject_id": str(subj.id), "query": "test query", "top_k": 4},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_pagination(self, client, admin_token):
        r = client.get(
            "/api/v1/documents?limit=5&offset=0",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["limit"] == 5
        assert body["offset"] == 0

    def test_upload_rejects_binary_text_file(self, client, admin_token, sample_subject):
        response = client.post(
            "/api/v1/documents",
            data={"subject_id": str(sample_subject.id), "title": "Binary"},
            files={"file": ("binary.txt", b"\x00\x01", "text/plain")},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 415

    def test_upload_rejects_mismatched_mime_type(self, client, admin_token, sample_subject):
        response = client.post(
            "/api/v1/documents",
            data={"subject_id": str(sample_subject.id), "title": "Wrong MIME"},
            files={"file": ("file.txt", b"plain text", "application/pdf")},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 415

    def test_upload_rejects_oversized_file(self, client, admin_token, sample_subject):
        response = client.post(
            "/api/v1/documents",
            data={"subject_id": str(sample_subject.id), "title": "Large"},
            files={"file": ("large.txt", b"x" * (10 * 1024 * 1024 + 1), "text/plain")},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 413

    def test_pdf_upload_topics_api_and_reindex_end_to_end(
        self, client, admin_token, db, sample_subject, sample_pdf_bytes, fake_embeddings, tmp_path
    ):
        from app.agents.schemas import ExtractedTopic, TopicExtraction
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)
        retriever = KnowledgeRetriever(
            store=store,
            session_factory=_cm_factory(db),
            k=4,
            min_score=-1.0,
        )
        gateway = client.app.state.agent.gateway
        topic = TopicExtraction(
            topics=[
                ExtractedTopic(
                    name="PDF fundamentals",
                    description="Text extracted from the uploaded PDF.",
                    chunk_indices=[0],
                )
            ]
        )
        gateway.topic_queue.extend([topic, topic])
        client.app.state.agent.retriever = retriever

        response = client.post(
            "/api/v1/documents",
            data={"subject_id": str(sample_subject.id), "title": "PDF pipeline check"},
            files={"file": ("pipeline-check.pdf", sample_pdf_bytes, "application/pdf")},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 202, response.text
        document_id = response.json()["id"]

        document_response = client.get(
            f"/api/v1/documents/{document_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert document_response.status_code == 200, document_response.text
        assert document_response.json()["status"] == "indexed"
        assert document_response.json()["error_message"] is None

        topics_response = client.get(
            f"/api/v1/subjects/{sample_subject.id}/topics",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert topics_response.status_code == 200, topics_response.text
        topics = topics_response.json()
        assert [item["name"] for item in topics] == ["PDF fundamentals"]

        chunks, retrieval_status = retriever.retrieve(
            str(sample_subject.id), "Hello PDF", topics[0]["id"]
        )
        assert retrieval_status == "ok"
        assert len(chunks) == 1
        assert "Hello PDF" in chunks[0].content

        reindex_response = client.post(
            f"/api/v1/documents/{document_id}/reindex",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert reindex_response.status_code == 202, reindex_response.text
        document_response = client.get(
            f"/api/v1/documents/{document_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert document_response.json()["status"] == "indexed"
        topics_response = client.get(
            f"/api/v1/subjects/{sample_subject.id}/topics",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert topics_response.status_code == 200
        assert [item["name"] for item in topics_response.json()] == ["PDF fundamentals"]
