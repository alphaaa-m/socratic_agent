"""Gemini Embedding 2 REST adapter. Keep each chunk a distinct request."""

import math

import httpx

MODEL = "models/gemini-embedding-2"
DIM = 768


class GeminiEmbeddings:
    def __init__(self, key, transport=None):
        self.client = httpx.Client(
            base_url="https://generativelanguage.googleapis.com/v1beta/",
            headers={"x-goog-api-key": key},
            timeout=30,
            transport=transport,
        )

    def _batch(self, texts):
        requests = [
            {
                "model": MODEL,
                "content": {"parts": [{"text": s}]},
                "outputDimensionality": DIM,
            }
            for s in texts
        ]
        response = self.client.post(
            f"{MODEL}:batchEmbedContents", json={"requests": requests}
        )
        if response.is_error:
            raise RuntimeError(
                f"Gemini embedding failed (HTTP {response.status_code})."
            )
        vectors = [item["values"] for item in response.json()["embeddings"]]
        if len(vectors) != len(texts) or any(
            len(v) != DIM or not all(map(math.isfinite, v)) or not any(v)
            for v in vectors
        ):
            raise ValueError("Invalid Gemini embedding response.")
        return vectors

    def documents(self, texts):
        vectors = []
        for start in range(0, len(texts), 32):
            vectors.extend(
                self._batch(
                    [f"title: none | text: {s}" for s in texts[start : start + 32]]
                )
            )
        return vectors

    def query(self, query):
        return self._batch([f"task: search result | query: {query}"])[0]
