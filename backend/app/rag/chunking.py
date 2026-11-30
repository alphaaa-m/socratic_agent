"""Text chunking -- Phase 7 (docs §17.2 step 5).

Splits text into overlapping chunks using RecursiveCharacterTextSplitter.
"""

from langchain_text_splitters import RecursiveCharacterTextSplitter


def split(text: str, size: int = 800, overlap: int = 120) -> list[str]:
    """Split *text* into chunks.  Empty chunks are removed.  Stable order."""
    if size < 1:
        raise ValueError("Chunk size must be greater than zero.")
    if overlap < 0 or overlap >= size:
        raise ValueError("Chunk overlap must be between zero and chunk size.")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
        length_function=len,
        strip_whitespace=True,
    )
    chunks = splitter.split_text(text)
    return [c for c in chunks if c.strip()]
