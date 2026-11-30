import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DB
from app.core.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: DB, request: Request):
    settings = get_settings()
    result = {"status": "ok", "database": "ok", "vector_store": "disabled"}

    if settings.rag_enabled:
        # Check actual vector store health
        try:
            agent = getattr(request.app.state, "agent", None)
            retriever = getattr(agent, "retriever", None) if agent else None
            store = getattr(retriever, "store", None) if retriever else None
            if store is not None and hasattr(store, "health"):
                result["vector_store"] = "ok" if store.health() else "error"
            elif retriever is not None and hasattr(retriever, "health"):
                result["vector_store"] = "ok" if retriever.health() else "error"
            else:
                result["vector_store"] = "error"
        except Exception:
            logger.exception("vector store health check failed")
            result["vector_store"] = "error"

    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        result.update(status="error", database="error")
        return JSONResponse(result, status_code=503)

    if result["vector_store"] == "error":
        result["status"] = "error"

    return result
