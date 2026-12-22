"""RAG retriever wrapper -- Phase 7 (docs §17).

Thin wrapper that delegates to the injected retriever.
"""


class KnowledgeRetrieverCapability:
    """Thin wrapper around the retriever for the agent capabilities layer."""

    def __init__(self, retriever=None):
        self.retriever = retriever

    def retrieve(self, subject_id: str, query: str, topic_id: str | None = None):
        """Delegate to the underlying retriever."""
        if self.retriever is None:
            return [], "off"
        return self.retriever.retrieve(subject_id, query, topic_id=topic_id)
