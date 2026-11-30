#!/usr/bin/env python
"""Rebuild subject FAISS indexes from PostgreSQL chunk text."""

import argparse
import logging
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild FAISS indexes from PostgreSQL")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="Rebuild all subject indexes")
    group.add_argument("--subject", help="Rebuild one subject index by UUID")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logger = logging.getLogger(__name__)

    from sqlalchemy import String, cast, create_engine, select, update
    from sqlalchemy.orm import sessionmaker

    from app.core.config import get_settings
    from app.models.document_chunk import DocumentChunk
    from app.models.knowledge_document import KnowledgeDocument
    from app.rag.embeddings import get_embeddings
    from app.rag.vector_store_faiss import FaissVectorStore

    settings = get_settings()
    if not settings.rag_enabled:
        parser.error("RAG_ENABLED must be true to re-index.")
    if args.subject:
        try:
            subject_filter = str(UUID(args.subject))
        except ValueError:
            parser.error("--subject must be a UUID.")
    else:
        subject_filter = None

    engine = create_engine(settings.database_url)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    try:
        store = FaissVectorStore(
            settings.faiss_index_dir,
            get_embeddings(settings),
            dim=384,
        )
        if subject_filter is not None and not store.health():
            parser.error("The FAISS manifest is invalid; use --all to rebuild every subject.")

        with session_factory() as db:
            statement = select(
                KnowledgeDocument.subject_id,
                KnowledgeDocument.id,
                DocumentChunk.vector_id,
                DocumentChunk.content,
            ).join(DocumentChunk, DocumentChunk.document_id == KnowledgeDocument.id)
            if subject_filter is not None:
                statement = statement.where(
                    KnowledgeDocument.subject_id == UUID(subject_filter)
                )
            rows = db.execute(statement.order_by(DocumentChunk.vector_id)).all()

        chunks_by_subject: dict[str, list[tuple[int, str, str]]] = {}
        for subject_id, document_id, vector_id, content in rows:
            chunks_by_subject.setdefault(str(subject_id), []).append(
                (vector_id, str(document_id), content)
            )

        if subject_filter is not None:
            subject_ids = {subject_filter}
        else:
            index_subjects = {path.stem for path in Path(settings.faiss_index_dir).glob("*.faiss")}
            subject_ids = set(chunks_by_subject) | index_subjects
        if not subject_ids:
            logger.info("No chunks or indexes found.")
            if args.all:
                store.mark_manifest_current()
            return

        indexed_document_ids: set[UUID] = set()
        for subject_id in sorted(subject_ids):
            records = chunks_by_subject.get(subject_id, [])
            vector_ids = [record[0] for record in records]
            texts = [record[2] for record in records]
            logger.info("Rebuilding subject %s with %d chunks", subject_id, len(records))
            store.rebuild(subject_id, vector_ids, texts)
            indexed_document_ids.update(UUID(record[1]) for record in records)

        if args.all:
            store.mark_manifest_current()

        if indexed_document_ids:
            with session_factory() as db:
                db.execute(
                    update(DocumentChunk)
                    .where(DocumentChunk.document_id.in_(indexed_document_ids))
                    .values(embedding_reference=cast(DocumentChunk.vector_id, String))
                )
                for document_id in indexed_document_ids:
                    db.execute(
                        update(KnowledgeDocument)
                        .where(KnowledgeDocument.id == document_id)
                        .values(status="indexed", error_message=None)
                    )
                db.commit()
        logger.info("Re-index complete.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
