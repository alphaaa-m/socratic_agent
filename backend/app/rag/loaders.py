"""Document loaders -- Phase 7 (docs §17.2 step 4).

Extract plain text from PDF, TXT, and MD files.
"""

import tempfile
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader


def load_text(content: bytes, ext: str) -> str:
    """Extract text from raw file bytes given its extension.

    Returns clean text.  Raises ``ValueError`` if the result is empty.
    """
    ext = ext.lower().lstrip(".")
    if ext not in {"pdf", "txt", "md"}:
        raise ValueError(f"Unsupported extension: {ext}")

    with tempfile.TemporaryDirectory(prefix="socratic-rag-") as directory:
        path = Path(directory) / f"source.{ext}"
        path.write_bytes(content)
        if ext == "pdf":
            pages = PyPDFLoader(str(path)).load()
            empty_message = "PDF produced no text."
        else:
            pages = TextLoader(str(path), encoding="utf-8").load()
            empty_message = "File is empty."

    text = "\n".join(page.page_content for page in pages).strip()
    if not text:
        raise ValueError(empty_message)
    return text
