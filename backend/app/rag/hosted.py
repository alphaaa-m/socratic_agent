"""Exact cosine search over private Supabase vectors, scoped to one subject."""

import json
import re

from sqlalchemy import text

from app.rag.gemini import GeminiEmbeddings
from app.rag.storage import DocumentStorage

INDEXED = """
    JOIN public.document_chunks c ON c.vector_id = e.vector_id
    JOIN public.knowledge_documents d ON d.id = c.document_id
    WHERE d.subject_id = :subject AND d.status = 'indexed'
"""


class HostedStore:
    def __init__(self, session_factory, embeddings, storage):
        self.session_factory = session_factory
        self.embeddings = embeddings
        self.storage = storage

    @classmethod
    def from_settings(cls, settings, session_factory):
        if not settings.google_api_key or not settings.supabase_secret_key:
            raise ValueError("Hosted RAG needs GOOGLE_API_KEY and SUPABASE_SECRET_KEY.")
        if not re.fullmatch(
            r"https://[a-z0-9]+\.supabase\.co/?", settings.supabase_url
        ):
            raise ValueError("Set SUPABASE_URL to the HTTPS Supabase project URL.")
        return cls(
            session_factory,
            GeminiEmbeddings(settings.google_api_key.get_secret_value()),
            DocumentStorage(
                settings.supabase_url, settings.supabase_secret_key.get_secret_value()
            ),
        )

    def health(self):
        with self.session_factory() as db:
            db.execute(text("SELECT embedding FROM maiexis_rag.embeddings LIMIT 0"))
        return True

    def add(self, subject_id, vector_ids, texts):
        if len(vector_ids) != len(texts):
            raise ValueError("Mismatched vector IDs and texts.")
        # Finish remote calls before checking out a database connection.
        vectors = self.embeddings.documents(texts)
        payload = [{"id": i, "v": v} for i, v in zip(vector_ids, vectors, strict=True)]
        with self.session_factory() as db:
            result = db.execute(
                text("""
                INSERT INTO maiexis_rag.embeddings (vector_id, embedding)
                SELECT c.vector_id, CAST(x.v AS text)::extensions.vector
                FROM jsonb_to_recordset(CAST(:items AS jsonb)) AS x(id bigint, v jsonb)
                JOIN public.document_chunks c ON c.vector_id = x.id
                JOIN public.knowledge_documents d ON d.id = c.document_id
                WHERE d.subject_id = :subject
                ON CONFLICT (vector_id) DO UPDATE SET embedding = excluded.embedding
                RETURNING vector_id
            """),
                {"items": json.dumps(payload, allow_nan=False), "subject": subject_id},
            )
            if len(result.all()) != len(vector_ids):
                raise ValueError("Chunks missing or outside the selected subject.")
            db.commit()

    def remove(self, subject_id, vector_ids):
        if not vector_ids:
            return
        with self.session_factory() as db:
            db.execute(
                text("""
                DELETE FROM maiexis_rag.embeddings e
                USING public.document_chunks c, public.knowledge_documents d
                WHERE e.vector_id = c.vector_id AND d.id = c.document_id
                AND d.subject_id = :subject AND e.vector_id = ANY(:ids)
            """),
                {"subject": subject_id, "ids": vector_ids},
            )
            db.commit()

    def search(self, subject_id, query, k):
        args = {"subject": subject_id}
        with self.session_factory() as db:
            if not db.scalar(
                text("SELECT 1 FROM maiexis_rag.embeddings e " + INDEXED + " LIMIT 1"),
                args,
            ):
                return []
        vector = self.embeddings.query(query)
        with self.session_factory() as db:
            rows = db.execute(
                text(
                    """
                SELECT e.vector_id, 1 - (e.embedding OPERATOR(extensions.<=>)
                        CAST(:query AS extensions.vector)) AS score
                FROM maiexis_rag.embeddings e
            """
                    + INDEXED
                    + " ORDER BY score DESC, e.vector_id LIMIT :k"
                ),
                {**args, "query": json.dumps(vector, allow_nan=False), "k": k},
            )
            return [(i, float(score)) for i, score in rows]

    def rebuild(self, subject_id, vector_ids, texts):
        # Deleted chunks cascade in Postgres. Replace the remaining vectors atomically.
        self.add(subject_id, vector_ids, texts)
