import json
from uuid import uuid4

import httpx
import pytest

from app.agents.factory import _build_retriever
from app.core.config import Settings
from app.rag.gemini import DIM, GeminiEmbeddings
from app.rag.hosted import HostedStore
from app.rag.loaders import load_text
from app.rag.storage import BUCKET, DocumentStorage


def test_hosted_factory_without_local_models():
    settings = Settings(
        _env_file=None,
        database_url="postgresql://localhost/test",
        jwt_secret="x" * 32,
        rag_backend="pgvector",
        rag_enabled=True,
        google_api_key="test",
        supabase_secret_key="test",
        supabase_url="https://demo.supabase.co",
    )
    retriever = _build_retriever(settings, session_factory=object())
    assert isinstance(retriever.store, HostedStore)


def test_gemini_separates_chunks_and_queries():
    calls = []

    def handler(request):
        assert request.headers["x-goog-api-key"] == "test"
        assert request.url.path.endswith("/gemini-embedding-2:batchEmbedContents")
        batch = json.loads(request.content)["requests"]
        calls.append([item["content"]["parts"][0]["text"] for item in batch])
        assert all(item["outputDimensionality"] == DIM for item in batch)
        return httpx.Response(
            200, json={"embeddings": [{"values": [1.0] * DIM} for _ in batch]}
        )

    provider = GeminiEmbeddings("test", httpx.MockTransport(handler))
    assert len(provider.documents(["hello"] * 33)) == 33
    assert len(provider.query("why")) == DIM
    assert list(map(len, calls)) == [32, 1, 1]
    assert calls[0][0] == "title: none | text: hello"
    assert calls[-1] == ["task: search result | query: why"]


@pytest.mark.parametrize("status", [200, 429])
def test_no_invalid_vectors_on_error(status):
    transport = httpx.MockTransport(
        lambda r: httpx.Response(status, json={"embeddings": []})
    )
    with pytest.raises((RuntimeError, ValueError)):
        GeminiEmbeddings("test", transport).query("hello")


def test_private_storage_lifecycle():
    doc = uuid4()
    methods = []

    def handler(request):
        methods.append(request.method)
        assert request.headers["apikey"] == "test"
        if len(methods) == 1:
            return httpx.Response(404)
        if len(methods) == 2:
            assert json.loads(request.content)["public"] is False
        if len(methods) == 4:
            assert request.url.path.endswith(f"/{BUCKET}/{doc}.txt")
            assert request.content == b"example"
        if request.method == "DELETE":
            assert json.loads(request.content) == {"prefixes": [f"{doc}.txt"]}
        return httpx.Response(200, json={"public": False})

    service = DocumentStorage(
        "https://test.supabase.co", "test", httpx.MockTransport(handler)
    )
    service.upload(doc, "txt", b"example")
    service.delete(doc, "txt")
    assert methods == ["GET", "POST", "GET", "POST", "DELETE"]


def test_public_bucket_rejected():
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, json={"public": True})
    )
    with pytest.raises(RuntimeError, match="private"):
        DocumentStorage("https://test.supabase.co", "test", transport).upload(
            uuid4(), "pdf", b"x"
        )


def test_text_extraction():
    assert load_text(b"example", "txt") == "example"
    assert load_text(b"# Chapter 1", "md") == "# Chapter 1"
    with pytest.raises(ValueError):
        load_text(b"  ", "txt")
