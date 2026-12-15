"""Document endpoints (docs §18.10) -- Phase 7 (admin only).

``/documents/search`` is defined before ``/documents/{document_id}`` so that
FastAPI does not read ``search`` as an ID.
"""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Form, Query, Request, UploadFile

from app.api.deps import DB, AdminUser
from app.core.config import get_settings
from app.schemas.common import Page
from app.schemas.document import (
    ChunkResponse,
    DocumentResponse,
    RetrievalTestRequest,
    RetrievedChunkResponse,
)

router = APIRouter(prefix="/documents", tags=["documents"])
_SUBJECT_ID_QUERY = Query(None)
_STATUS_QUERY = Query(None)
_LIST_LIMIT_QUERY = Query(20, ge=1, le=100)
_OFFSET_QUERY = Query(0, ge=0)
_SUBJECT_ID_FORM = Form(...)
_TITLE_FORM = Form(...)
_DESCRIPTION_FORM = Form(None)
_SOURCE_FORM = Form(None)


def _get_vector_store(request: Request):
    """Get the vector store from the agent's retriever if available."""
    agent = getattr(request.app.state, "agent", None)
    if agent is None:
        return None
    retriever = getattr(agent, "retriever", None)
    if retriever is None:
        return None
    return getattr(retriever, "store", None)


def _get_session_factory(request: Request):
    """Get the session factory from the agent's retriever if available."""
    agent = getattr(request.app.state, "agent", None)
    if agent is None:
        return None
    retriever = getattr(agent, "retriever", None)
    if retriever is None:
        return None
    return getattr(retriever, "session_factory", None)


def _get_gateway(request: Request):
    agent = getattr(request.app.state, "agent", None)
    return getattr(agent, "gateway", None)


def _doc_service(db, request, task_scheduler=None):
    from app.services.document_service import DocumentService

    return DocumentService(
        db,
        vector_store=_get_vector_store(request),
        session_factory=_get_session_factory(request),
        settings=get_settings(),
        task_scheduler=task_scheduler,
        gateway=_get_gateway(request),
    )


# ------------------------------------------------------------------
# /documents/search  ← MUST be before /{document_id}
# ------------------------------------------------------------------
@router.post("/search", response_model=list[RetrievedChunkResponse])
def test_retrieval(body: RetrievalTestRequest, user: AdminUser, db: DB, request: Request):
    return _doc_service(db, request).search(user, body.subject_id, body.query, body.top_k)


# ------------------------------------------------------------------
# Collection endpoints
# ------------------------------------------------------------------
@router.get("", response_model=Page[DocumentResponse])
def list_documents(
    user: AdminUser,
    db: DB,
    request: Request,
    subject_id: UUID | None = _SUBJECT_ID_QUERY,
    status: str | None = _STATUS_QUERY,
    limit: int = _LIST_LIMIT_QUERY,
    offset: int = _OFFSET_QUERY,
):
    return _doc_service(db, request).list(user, subject_id=subject_id, status=status, limit=limit, offset=offset)


@router.post("", response_model=DocumentResponse, status_code=202)
async def upload_document(
    user: AdminUser,
    db: DB,
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile,
    subject_id: UUID = _SUBJECT_ID_FORM,
    title: str = _TITLE_FORM,
    description: str | None = _DESCRIPTION_FORM,
    source: str | None = _SOURCE_FORM,
):
    settings = get_settings()
    try:
        content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    finally:
        await file.close()
    return _doc_service(db, request, background_tasks.add_task).upload(
        user,
        subject_id,
        title,
        file.filename or "unknown",
        content,
        description=description,
        source=source,
        content_type=file.content_type,
    )


# ------------------------------------------------------------------
# Single document endpoints
# ------------------------------------------------------------------
@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: UUID, user: AdminUser, db: DB, request: Request):
    return _doc_service(db, request).get(user, document_id)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: UUID, user: AdminUser, db: DB, request: Request):
    _doc_service(db, request).delete(user, document_id)


@router.post("/{document_id}/reindex", response_model=DocumentResponse, status_code=202)
def reindex_document(
    document_id: UUID,
    user: AdminUser,
    db: DB,
    request: Request,
    background_tasks: BackgroundTasks,
):
    return _doc_service(db, request, background_tasks.add_task).reindex(user, document_id)


@router.get("/{document_id}/chunks", response_model=Page[ChunkResponse])
def list_chunks(
    document_id: UUID,
    user: AdminUser,
    db: DB,
    request: Request,
    limit: int = _LIST_LIMIT_QUERY,
    offset: int = _OFFSET_QUERY,
):
    return _doc_service(db, request).chunks(user, document_id, limit, offset)
