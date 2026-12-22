"""Document and RAG service (FR-DOC-*, FR-RAG-*)."""

from __future__ import annotations

import hashlib
import logging
import mimetypes
from collections.abc import Callable
from uuid import UUID

from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, BadRequestError, ConflictError, NotFoundError
from app.core.ids import require_uuid
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_document import KnowledgeDocument
from app.models.learning_session import LearningSession
from app.models.subject import Subject
from app.models.topic import Topic
from app.models.topic_chunk import topic_chunks
from app.models.user import User
from app.rag.vector_store import VectorStore
from app.schemas.common import Page
from app.schemas.document import ChunkResponse, DocumentResponse, RetrievedChunkResponse

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {"pdf", "txt", "md"}
ALLOWED_MIMES_BY_EXTENSION = {
    "pdf": {"application/pdf"},
    "txt": {"text/plain"},
    "md": {"text/markdown", "text/x-markdown", "text/plain"},
}
MAGIC_SIGNATURES = {"pdf": b"%PDF"}


class UnsupportedMediaTypeError(BadRequestError):
    status_code = 415
    code = "UNSUPPORTED_MEDIA_TYPE"
    message = "File type is not supported."


class PayloadTooLargeError(BadRequestError):
    status_code = 413
    code = "PAYLOAD_TOO_LARGE"
    message = "File is too large."


class VectorStoreError(AppError):
    status_code = 502
    code = "VECTOR_STORE_ERROR"
    message = "The vector store could not complete the request."


class RagUnavailableError(AppError):
    status_code = 503
    code = "RAG_UNAVAILABLE"
    message = "Document indexing is unavailable."


def _validate_extension(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaTypeError(
            f"Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    return ext


def _validate_mime(filename: str, content_type: str | None = None) -> None:
    ext = _validate_extension(filename)
    allowed = ALLOWED_MIMES_BY_EXTENSION[ext]
    guessed, _ = mimetypes.guess_type(filename)
    if guessed and guessed.lower() not in allowed:
        raise UnsupportedMediaTypeError(f"MIME type {guessed} does not match the file extension.")
    if content_type:
        declared = content_type.split(";", 1)[0].strip().lower()
        if declared not in allowed:
            raise UnsupportedMediaTypeError(f"MIME type {declared} is not allowed for .{ext} files.")


def _validate_magic_bytes(content: bytes, ext: str) -> None:
    signature = MAGIC_SIGNATURES.get(ext)
    if signature is not None:
        if not content.startswith(signature):
            raise UnsupportedMediaTypeError(
                f"File does not appear to be a valid {ext.upper()} file."
            )
        return
    if ext in {"txt", "md"}:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnsupportedMediaTypeError("File appears to be binary, not text.") from exc
        if "\x00" in text:
            raise UnsupportedMediaTypeError("File appears to be binary, not text.")


def _validate_size(content: bytes, max_mb: int) -> None:
    if len(content) > max_mb * 1024 * 1024:
        raise PayloadTooLargeError(f"File exceeds {max_mb} MB limit.")


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class DocumentService:
    def __init__(
        self,
        db: Session,
        vector_store: VectorStore | None = None,
        session_factory=None,
        settings: Settings | None = None,
        *,
        task_scheduler: Callable[..., object] | None = None,
        sync_ingestion: bool = False,
        gateway=None,
    ):
        self.db = db
        self.vector_store = vector_store
        self.storage = getattr(vector_store, "storage", None)
        self.session_factory = session_factory
        self.settings = settings
        self.task_scheduler = task_scheduler
        self.sync_ingestion = sync_ingestion
        self.gateway = gateway

    def upload(
        self,
        user: User,
        subject_id: UUID | str,
        title: str,
        file_name: str,
        content: bytes,
        description: str | None = None,
        source: str | None = None,
        content_type: str | None = None,
    ) -> DocumentResponse:
        """Validate, deduplicate, register and schedule background ingestion."""
        subject_uuid = require_uuid(subject_id, label="subject_id")
        subject = self.db.scalar(
            select(Subject).where(
                Subject.id == subject_uuid,
                Subject.visible_to(user.id),
            )
        )
        if subject is None:
            raise NotFoundError("Subject not found.")

        title = title.strip()
        if not title or len(title) > 255:
            raise BadRequestError("Title must contain between 1 and 255 characters.")
        if len(file_name) > 255:
            raise BadRequestError("File name must be 255 characters or fewer.")

        ext = _validate_extension(file_name)
        max_mb = self.settings.max_upload_mb if self.settings else 10
        _validate_size(content, max_mb)
        _validate_mime(file_name, content_type)
        _validate_magic_bytes(content, ext)

        content_hash = _sha256(content)
        existing = self.db.scalar(
            select(KnowledgeDocument.id).where(
                KnowledgeDocument.subject_id == subject_uuid,
                KnowledgeDocument.content_hash == content_hash,
            )
        )
        if existing is not None:
            raise ConflictError("This document has already been uploaded for this subject.")
        self._require_indexing()

        doc = KnowledgeDocument(
            subject_id=subject_uuid,
            title=title,
            description=description,
            file_name=file_name,
            source=source,
            content_hash=content_hash,
            status="pending",
            uploaded_by=user.id,
        )
        self.db.add(doc)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "This document has already been uploaded for this subject."
            ) from exc
        if self.storage is not None:
            doc_id = doc.id
            try:
                self.storage.upload(doc_id, ext, content)
            except Exception as exc:
                self.db.rollback()
                raise VectorStoreError("Private document storage upload failed.") from exc
            try:
                self.db.commit()
            except Exception:
                self.db.rollback()
                self.storage.delete(doc_id, ext)
                raise
        else:
            self.db.commit()
        self.db.refresh(doc)
        response = DocumentResponse.model_validate(doc)

        self._schedule_ingestion(str(doc.id), content, ext)
        return response

    def list(
        self,
        user: User,
        subject_id: UUID | str | None = None,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Page[DocumentResponse]:
        """List documents scoped to subjects visible to the administrator."""
        filters = [
            KnowledgeDocument.subject_id.in_(
                select(Subject.id).where(Subject.visible_to(user.id))
            )
        ]
        if subject_id is not None:
            filters.append(
                KnowledgeDocument.subject_id == require_uuid(subject_id, label="subject_id")
            )
        if status is not None:
            if status not in {"pending", "processing", "indexed", "failed"}:
                raise BadRequestError("Status must be pending, processing, indexed or failed.")
            filters.append(KnowledgeDocument.status == status)

        total = self.db.scalar(
            select(func.count()).select_from(KnowledgeDocument).where(*filters)
        ) or 0
        documents = list(
            self.db.scalars(
                select(KnowledgeDocument)
                .where(*filters)
                .order_by(KnowledgeDocument.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        return Page(
            items=[DocumentResponse.model_validate(doc) for doc in documents],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get(self, user: User, document_id: UUID | str) -> DocumentResponse:
        doc = self._get_document(user, document_id)
        return DocumentResponse.model_validate(doc)

    def delete(self, user: User, document_id: UUID | str) -> None:
        """Delete any non-missing document while serializing its vector mutations."""
        doc = self._get_document(user, document_id, for_update=True)
        vector_ids = list(
            self.db.scalars(
                select(DocumentChunk.vector_id).where(DocumentChunk.document_id == doc.id)
            )
        )

        if self.storage is not None:
            # Hosted vectors are removed by the chunk foreign key cascade.
            try:
                self.storage.delete(doc.id, _validate_extension(doc.file_name))
            except Exception as exc:
                raise VectorStoreError("Private document removal failed.") from exc
        elif vector_ids:
            if self.vector_store is None:
                raise VectorStoreError("Vector store is unavailable; document was not deleted.")
            try:
                self.vector_store.remove(str(doc.subject_id), vector_ids)
            except Exception as exc:
                logger.exception("failed to remove vectors for document %s", doc.id)
                raise VectorStoreError("Vector store removal failed.") from exc

        self.db.delete(doc)
        self.db.flush()
        self.db.execute(
            delete(Topic).where(
                Topic.subject_id == doc.subject_id,
                ~exists(select(topic_chunks.c.topic_id).where(topic_chunks.c.topic_id == Topic.id)),
                ~exists(select(LearningSession.id).where(LearningSession.topic_id == Topic.id)),
            )
        )
        self.db.commit()

    def reindex(self, user: User, document_id: UUID | str) -> DocumentResponse:
        """Re-embed persisted chunk text without requiring the original upload."""
        self._require_indexing()
        doc = self._get_document(user, document_id)
        self._ensure_not_processing(doc)
        chunk_count = self.db.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == doc.id)
        ) or 0
        if chunk_count == 0:
            raise ConflictError("Document has no stored chunks to re-index.")

        doc.status = "processing"
        doc.error_message = None
        self.db.commit()
        self._schedule_reindex(str(doc.id))
        self.db.refresh(doc)
        return DocumentResponse.model_validate(doc)

    def chunks(
        self,
        user: User,
        document_id: UUID | str,
        limit: int = 20,
        offset: int = 0,
    ) -> Page[ChunkResponse]:
        doc = self._get_document(user, document_id)
        filters = [DocumentChunk.document_id == doc.id]
        total = self.db.scalar(
            select(func.count()).select_from(DocumentChunk).where(*filters)
        ) or 0
        chunks = list(
            self.db.scalars(
                select(DocumentChunk)
                .where(*filters)
                .order_by(DocumentChunk.chunk_index.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        return Page(
            items=[ChunkResponse.model_validate(chunk) for chunk in chunks],
            total=total,
            limit=limit,
            offset=offset,
        )

    def search(
        self,
        user: User,
        subject_id: UUID | str,
        query: str,
        top_k: int = 4,
    ) -> list[RetrievedChunkResponse]:
        """Return ranked indexed chunks for the requested visible subject."""
        subject_uuid = require_uuid(subject_id, label="subject_id")
        subject = self.db.scalar(
            select(Subject.id).where(
                Subject.id == subject_uuid,
                Subject.visible_to(user.id),
            )
        )
        if subject is None:
            raise NotFoundError("Subject not found.")
        if self.vector_store is None:
            return []

        # End the authorization read transaction before search embeds the query.
        self.db.rollback()
        try:
            hits = self.vector_store.search(str(subject_uuid), query, top_k)
        except Exception as exc:
            raise VectorStoreError("Document search failed. Check the embedding service and quota.") from exc
        min_score = self.settings.rag_min_score if self.settings else 0.35
        hits = [(vector_id, score) for vector_id, score in hits if score >= min_score]
        if not hits:
            return []

        rows = self.db.execute(
            select(
                DocumentChunk.vector_id,
                DocumentChunk.id,
                DocumentChunk.document_id,
                DocumentChunk.content,
                KnowledgeDocument.title,
            )
            .join(KnowledgeDocument, KnowledgeDocument.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.vector_id.in_([vector_id for vector_id, _ in hits]),
                KnowledgeDocument.subject_id == subject_uuid,
                KnowledgeDocument.status == "indexed",
            )
        ).all()
        by_vector_id = {row.vector_id: row for row in rows}
        return [
            RetrievedChunkResponse(
                chunk_id=row.id,
                document_id=row.document_id,
                title=row.title,
                content=row.content,
                score=score,
            )
            for vector_id, score in hits
            if (row := by_vector_id.get(vector_id)) is not None
        ]

    def _get_document(
        self, user: User, document_id: UUID | str, *, for_update: bool = False
    ) -> KnowledgeDocument:
        document_uuid = require_uuid(document_id, label="document_id")
        query = (
            select(KnowledgeDocument)
            .join(Subject, Subject.id == KnowledgeDocument.subject_id)
            .where(
                KnowledgeDocument.id == document_uuid,
                Subject.visible_to(user.id),
            )
        )
        if for_update:
            query = query.with_for_update(of=KnowledgeDocument)
        doc = self.db.scalar(query)
        if doc is None:
            raise NotFoundError("Document not found.")
        return doc

    def _require_indexing(self) -> None:
        if (
            self.vector_store is None
            or self.session_factory is None
            or not callable(getattr(self.gateway, "extract_topics", None))
        ):
            raise RagUnavailableError()
        if not self.sync_ingestion and self.task_scheduler is None:
            raise RuntimeError("A background task scheduler is required for document ingestion.")

    @staticmethod
    def _ensure_not_processing(doc: KnowledgeDocument) -> None:
        if doc.status in {"pending", "processing"}:
            raise ConflictError("Document processing is already in progress.")

    def _schedule_ingestion(self, document_id: str, content: bytes, ext: str) -> None:
        from app.rag.ingestion import ingest_document

        kwargs = {
            "chunk_size": self.settings.rag_chunk_size if self.settings else 800,
            "chunk_overlap": self.settings.rag_chunk_overlap if self.settings else 120,
        }
        args = (document_id, content, ext, self.session_factory, self.vector_store)
        kwargs["gateway"] = self.gateway
        self._schedule(ingest_document, args, kwargs)

    def _schedule_reindex(self, document_id: str) -> None:
        from app.rag.ingestion import reindex_document

        self._schedule(
            reindex_document,
            (document_id, self.session_factory, self.vector_store, self.gateway),
            {},
        )

    def _schedule(self, task: Callable, args: tuple, kwargs: dict) -> None:
        if self.sync_ingestion:
            task(*args, **kwargs)
        elif self.task_scheduler is not None:
            self.task_scheduler(task, *args, **kwargs)
