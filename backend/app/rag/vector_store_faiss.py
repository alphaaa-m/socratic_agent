"""FAISS vector store -- Phase 7 (docs §17.5).

One IndexIDMap2(IndexFlatIP) per subject.  Vectors are normalized so that
inner product equals cosine similarity.  The index file is saved atomically
(write to a temp file, then ``os.replace``).  A ``threading.RLock`` protects
all mutating operations.
"""

import json
import logging
import os
import tempfile
import threading
from pathlib import Path

import faiss
import numpy as np

logger = logging.getLogger(__name__)


class FaissVectorStore:
    def __init__(self, index_dir: str, embeddings, dim: int = 384):
        self.dir = Path(index_dir)
        self.emb = embeddings
        self.dim = dim
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._indexes: dict[str, faiss.Index] = {}
        self._manifest_ok = True
        self._indexes_ok = True
        self._load_indexes()

    # ------------------------------------------------------------------
    # Startup
    # ------------------------------------------------------------------

    def _load_indexes(self) -> None:
        """Load all existing .faiss files and validate the manifest."""
        for f in self.dir.glob("*.faiss"):
            try:
                index = faiss.read_index(str(f))
                if index.d != self.dim or not isinstance(index, faiss.IndexIDMap2):
                    raise ValueError(f"unexpected FAISS index type or dimension in {f.name}")
                self._indexes[f.stem] = index
            except Exception:
                logger.exception("failed to load FAISS index %s", f)
                self._indexes_ok = False
        self._check_manifest()

    def _check_manifest(self) -> None:
        """Compare manifest.json with the current embedding model settings."""
        manifest_path = self.dir / "manifest.json"
        model_name = getattr(self.emb, "model_name", None) or ""
        expected = {"model": model_name, "dim": self.dim}
        if manifest_path.exists():
            try:
                existing = json.loads(manifest_path.read_text())
                if existing.get("model") != expected["model"] or existing.get("dim") != expected["dim"]:
                    logger.error(
                        "manifest mismatch: expected %s, found %s -- re-index required",
                        expected,
                        existing,
                    )
                    self._manifest_ok = False
                    return
            except Exception:
                logger.exception("failed to read manifest.json")
                self._manifest_ok = False
                return
        elif self._indexes:
            logger.error("FAISS indexes exist but manifest.json is missing; re-index required")
            self._manifest_ok = False
            return
        # Write/update the manifest
        self._save_manifest(expected)

    def _save_manifest(self, data: dict[str, str | int]) -> None:
        manifest_path = self.dir / "manifest.json"
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.dir,
                prefix="manifest-",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_name = tmp.name
                json.dump(data, tmp, indent=2)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_name, manifest_path)
        finally:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)
        self._manifest_ok = True

    # ------------------------------------------------------------------
    # Core helpers
    # ------------------------------------------------------------------

    def _new_index(self) -> faiss.Index:
        return faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))

    def _vectors(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dim), dtype="float32")
        v = np.asarray(self.emb.embed_documents(texts), dtype="float32")
        if v.ndim != 2 or v.shape != (len(texts), self.dim):
            raise ValueError(
                f"Embedding model returned shape {v.shape}; expected {(len(texts), self.dim)}."
            )
        if not np.isfinite(v).all():
            raise ValueError("Embedding model returned non-finite values.")
        faiss.normalize_L2(v)
        return v

    def _subject_path(self, subject_id: str) -> Path:
        if (
            not subject_id
            or subject_id in {".", ".."}
            or Path(subject_id).name != subject_id
            or "/" in subject_id
            or "\\" in subject_id
        ):
            raise ValueError("subject_id must be a single path component.")
        return self.dir / f"{subject_id}.faiss"

    def _save(self, subject_id: str, index: faiss.Index | None = None) -> None:
        path = self._subject_path(subject_id)
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.dir, prefix=f"{subject_id}-", suffix=".tmp", delete=False
            ) as tmp:
                tmp_name = tmp.name
            faiss.write_index(
                index if index is not None else self._indexes[subject_id], tmp_name
            )
            os.replace(tmp_name, path)
        finally:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add(self, subject_id: str, vector_ids: list[int], texts: list[str]) -> None:
        if len(vector_ids) != len(texts):
            raise ValueError("vector_ids and texts must have the same length.")
        if not vector_ids:
            return
        vecs = self._vectors(texts)  # embed outside the lock (slow)
        with self._lock:
            if not self._manifest_ok or not self._indexes_ok:
                raise RuntimeError("FAISS manifest mismatch; re-index all subjects before adding vectors.")
            self._subject_path(subject_id)
            previous = self._indexes.get(subject_id)
            idx = faiss.clone_index(previous) if previous is not None else self._new_index()
            existing_ids = (
                set(faiss.vector_to_array(idx.id_map).tolist())
                if isinstance(idx, faiss.IndexIDMap2)
                else set()
            )
            if len(set(vector_ids)) != len(vector_ids) or existing_ids.intersection(vector_ids):
                raise ValueError("FAISS vector IDs must be unique within a subject index.")
            idx.add_with_ids(vecs, np.asarray(vector_ids, dtype="int64"))
            self._save(subject_id, idx)
            self._indexes[subject_id] = idx

    def remove(self, subject_id: str, vector_ids: list[int]) -> None:
        with self._lock:
            idx = self._indexes.get(subject_id)
            if idx is not None and len(vector_ids) > 0:
                new_index = faiss.clone_index(idx)
                new_index.remove_ids(np.asarray(vector_ids, dtype="int64"))
                self._save(subject_id, new_index)
                self._indexes[subject_id] = new_index

    def search(self, subject_id: str, query: str, k: int) -> list[tuple[int, float]]:
        if k <= 0:
            return []
        with self._lock:
            idx = self._indexes.get(subject_id)
            if idx is None or idx.ntotal == 0:
                return []
            if not self._manifest_ok or not self._indexes_ok:
                raise RuntimeError("FAISS index health check failed.")
        q = np.asarray([self.emb.embed_query(query)], dtype="float32")
        if q.shape != (1, self.dim) or not np.isfinite(q).all():
            raise ValueError(f"Embedding model returned an invalid query vector with shape {q.shape}.")
        faiss.normalize_L2(q)
        with self._lock:
            idx = self._indexes.get(subject_id)
            if idx is None or idx.ntotal == 0:
                return []
            actual_k = min(k, idx.ntotal)
            scores, ids = idx.search(q, actual_k)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i != -1]

    def rebuild(self, subject_id: str, vector_ids: list[int], texts: list[str]) -> None:
        if len(vector_ids) != len(texts):
            raise ValueError("vector_ids and texts must have the same length.")
        vecs = self._vectors(texts)
        idx = self._new_index()
        if vector_ids:
            idx.add_with_ids(vecs, np.asarray(vector_ids, dtype="int64"))
        with self._lock:
            self._subject_path(subject_id)
            self._save(subject_id, idx)
            self._indexes[subject_id] = idx

    def mark_manifest_current(self) -> None:
        """Record the embedding model and dimension after a complete rebuild."""
        with self._lock:
            self._save_manifest(
                {"model": getattr(self.emb, "model_name", None) or "", "dim": self.dim}
            )
            self._indexes_ok = True

    def health(self) -> bool:
        return (
            self.dir.exists()
            and os.access(self.dir, os.W_OK)
            and self._manifest_ok
            and self._indexes_ok
        )
