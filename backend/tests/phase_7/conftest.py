"""Phase 7 conftest: fake embeddings and shared fixtures."""

import hashlib
import uuid

import numpy as np
import pytest

from app.models.subject import Subject


class FakeEmbeddings:
    """Deterministic fake embeddings for CI (no model download needed).

    Returns a 384-d vector derived from a hash of the input text.
    """

    model_name = "fake-embeddings-test"
    DIM = 384

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._hash_vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._hash_vector(text)

    @staticmethod
    def _hash_vector(text: str) -> list[float]:
        h = hashlib.sha256(text.encode()).digest()
        rng = np.random.RandomState(int.from_bytes(h[:4], "big"))
        vec = rng.randn(FakeEmbeddings.DIM).astype("float32")
        vec /= np.linalg.norm(vec) + 1e-9
        return vec.tolist()


@pytest.fixture
def fake_embeddings():
    return FakeEmbeddings()


@pytest.fixture
def sample_subject(db):
    s = Subject(name=f"TestSubject-{uuid.uuid4().hex[:8]}", description="A test subject")
    db.add(s)
    db.flush()
    return s


@pytest.fixture
def second_subject(db):
    s = Subject(name=f"TestSubject2-{uuid.uuid4().hex[:8]}", description="Another subject")
    db.add(s)
    db.flush()
    return s


@pytest.fixture
def sample_pdf_bytes():
    """Build a minimal valid PDF with extractable text and a correct xref table."""
    stream = b"BT /F1 12 Tf 100 700 Td (Hello PDF) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "
        + str(len(stream)).encode()
        + b" >>\nstream\n"
        + stream
        + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_id, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{object_id} 0 obj\n".encode())
        pdf.extend(body + b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return bytes(pdf)


@pytest.fixture
def sample_txt_bytes():
    return b"This is a sample document about photosynthesis. " * 30


@pytest.fixture
def sample_md_bytes():
    return b"# Machine Learning\n\nMachine learning is a subset of AI. " * 30
