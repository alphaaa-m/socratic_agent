"""Phase 7 unit tests: chunking, loaders, FAISS vector store."""

import pytest

from app.rag.chunking import split
from app.rag.loaders import load_text


# ==========================================================================
# Chunking tests
# ==========================================================================
class TestChunking:
    def test_basic_split(self):
        text = "word " * 500  # ~2500 chars
        chunks = split(text, size=800, overlap=120)
        assert len(chunks) >= 2
        for c in chunks:
            assert len(c) <= 800 + 50  # small tolerance for word boundary
            assert c.strip()  # no empty chunks

    def test_no_empty_chunks(self):
        text = "   \n\n   word   \n\n   "
        chunks = split(text, size=800, overlap=120)
        assert all(c.strip() for c in chunks)

    def test_stable_order(self):
        text = "AAAA " * 200 + "BBBB " * 200
        chunks = split(text, size=100, overlap=20)
        assert "AAAA" in chunks[0]
        assert "BBBB" in chunks[-1]

    def test_small_text_single_chunk(self):
        chunks = split("Hello world", size=800, overlap=120)
        assert len(chunks) == 1
        assert chunks[0] == "Hello world"


# ==========================================================================
# Loader tests
# ==========================================================================
class TestLoaders:
    def test_load_txt(self, sample_txt_bytes):
        text = load_text(sample_txt_bytes, "txt")
        assert "photosynthesis" in text
        assert len(text) > 0

    def test_load_md(self, sample_md_bytes):
        text = load_text(sample_md_bytes, "md")
        assert "Machine Learning" in text

    def test_empty_txt_raises(self):
        with pytest.raises(ValueError, match="empty"):
            load_text(b"", "txt")

    def test_empty_whitespace_txt_raises(self):
        with pytest.raises(ValueError, match="empty"):
            load_text(b"   \n  ", "txt")

    def test_unsupported_extension(self):
        with pytest.raises(ValueError, match="Unsupported"):
            load_text(b"data", "exe")

    def test_load_pdf(self, sample_pdf_bytes):
        text = load_text(sample_pdf_bytes, "pdf")
        assert "Hello PDF" in text


# ==========================================================================
# FAISS vector store tests
# ==========================================================================
class TestFaissVectorStore:
    @pytest.fixture
    def store(self, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore

        return FaissVectorStore(str(tmp_path / "faiss"), fake_embeddings, dim=384)

    def test_add_and_search(self, store):
        store.add("subj1", [1, 2, 3], ["alpha text", "beta text", "gamma text"])
        results = store.search("subj1", "alpha text", k=2)
        assert len(results) > 0
        ids = [vid for vid, _ in results]
        assert 1 in ids  # "alpha text" should match itself

    def test_remove_deletes(self, store):
        store.add("subj1", [10, 20], ["remove me", "keep me"])
        store.remove("subj1", [10])
        results = store.search("subj1", "remove me", k=4)
        ids = [vid for vid, _ in results]
        assert 10 not in ids

    def test_save_and_load_round_trip(self, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore

        index_dir = str(tmp_path / "faiss2")
        store1 = FaissVectorStore(index_dir, fake_embeddings, dim=384)
        store1.add("subj1", [100, 200], ["hello world", "goodbye world"])

        # Create a new store instance that loads from disk
        store2 = FaissVectorStore(index_dir, fake_embeddings, dim=384)
        results = store2.search("subj1", "hello world", k=2)
        assert len(results) > 0

    def test_unknown_subject_returns_empty(self, store):
        results = store.search("nonexistent", "query", k=4)
        assert results == []

    def test_atomic_save_no_leftover_tmp(self, store, tmp_path):
        store.add("subj1", [1], ["test"])
        faiss_dir = tmp_path / "faiss"
        tmp_files = list(faiss_dir.glob("*.tmp"))
        assert len(tmp_files) == 0

    def test_scores_are_cosine(self, store):
        store.add("subj1", [1], ["exact match query"])
        results = store.search("subj1", "exact match query", k=1)
        assert len(results) == 1
        _, score = results[0]
        # Cosine similarity of identical text should be high (close to 1.0)
        assert score > 0.9

    def test_rebuild(self, store):
        store.add("subj1", [1, 2], ["old text a", "old text b"])
        store.rebuild("subj1", [3, 4], ["new text c", "new text d"])
        results = store.search("subj1", "new text c", k=4)
        ids = [vid for vid, _ in results]
        assert 3 in ids
        assert 1 not in ids

    def test_health(self, store):
        assert store.health() is True

    def test_manifest_saved(self, store, tmp_path):
        import json

        manifest_path = tmp_path / "faiss" / "manifest.json"
        assert manifest_path.exists()
        data = json.loads(manifest_path.read_text())
        assert data["model"] == "fake-embeddings-test"
        assert data["dim"] == 384

    def test_manifest_mismatch_marks_store_unhealthy(self, fake_embeddings, tmp_path):
        import json

        from app.rag.vector_store_faiss import FaissVectorStore

        index_dir = tmp_path / "faiss_mismatch"
        store = FaissVectorStore(str(index_dir), fake_embeddings, dim=384)
        store.add("subject", [1], ["indexed text"])
        manifest_path = index_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["model"] = "different-model"
        manifest_path.write_text(json.dumps(manifest))

        mismatched_store = FaissVectorStore(str(index_dir), fake_embeddings, dim=384)
        assert mismatched_store.health() is False
        with pytest.raises(RuntimeError, match="health check failed"):
            mismatched_store.search("subject", "query", k=1)


# ==========================================================================
# Subject separation tests
# ==========================================================================
class TestSubjectSeparation:
    def test_query_in_subject_a_never_returns_subject_b(self, fake_embeddings, tmp_path):
        from app.rag.vector_store_faiss import FaissVectorStore

        store = FaissVectorStore(str(tmp_path / "faiss_sep"), fake_embeddings, dim=384)
        store.add("subjA", [1, 2], ["subject A concept alpha", "subject A concept beta"])
        store.add("subjB", [3, 4], ["subject B concept gamma", "subject B concept delta"])

        results_a = store.search("subjA", "concept alpha", k=4)
        ids_a = [vid for vid, _ in results_a]
        assert all(vid in [1, 2] for vid in ids_a)

        results_b = store.search("subjB", "concept gamma", k=4)
        ids_b = [vid for vid, _ in results_b]
        assert all(vid in [3, 4] for vid in ids_b)
