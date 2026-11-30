"""Phase 7 RAG pipeline re-exports (docs §17)."""

from app.rag.chunking import split as chunk_text
from app.rag.ingestion import ingest_document
from app.rag.loaders import load_text as load_document

__all__ = ["chunk_text", "ingest_document", "load_document"]
