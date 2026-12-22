-- Optional hosted RAG storage. Apply after Alembic 0004_backend_only.
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE SCHEMA maiexis_rag;
REVOKE ALL ON SCHEMA maiexis_rag FROM PUBLIC, anon, authenticated;
CREATE TABLE maiexis_rag.embeddings (
    vector_id bigint PRIMARY KEY REFERENCES public.document_chunks(vector_id) ON DELETE CASCADE,
    embedding extensions.vector(768) NOT NULL
);
ALTER TABLE maiexis_rag.embeddings ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON maiexis_rag.embeddings FROM PUBLIC, anon, authenticated;
