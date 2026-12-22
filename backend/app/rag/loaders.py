"""Document loaders -- Phase 7 (docs §17.2 step 4).

Extract plain text from PDF, TXT, and MD files.
"""

from io import BytesIO

from pypdf import PdfReader


def load_text(content: bytes, ext: str) -> str:
    """Extract text from raw file bytes given its extension.

    Returns clean text.  Raises ``ValueError`` if the result is empty.
    """
    ext = ext.lower().lstrip(".")
    if ext not in {"pdf", "txt", "md"}:
        raise ValueError(f"Unsupported extension: {ext}")

    if ext == "pdf":
        reader = PdfReader(BytesIO(content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        empty_message = "PDF produced no text."
    else:
        text = content.decode("utf-8-sig").strip()
        empty_message = "File is empty."
    if not text:
        raise ValueError(empty_message)
    return text
