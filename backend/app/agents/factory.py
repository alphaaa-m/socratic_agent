"""Agent factory for a deterministic test gateway or a configured provider."""

import logging

from app.agents.llm_factory import build_chat_model
from app.agents.llm_gateway import FakeGateway, LangChainGateway
from app.agents.socratic_agent import SocraticAgent
from app.rag.retriever import KnowledgeRetriever, NullRetriever, UnavailableRetriever

logger = logging.getLogger(__name__)
_GROQ_STRICT_JSON_SCHEMA_MODELS = frozenset(
    {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}
)


def build_agent(settings, gateway=None, retriever=None, session_factory=None):
    """Build the single SocraticAgent.

    ``gateway`` stays injectable so all unit and API tests can remain offline.
    ``retriever`` is injectable for tests; if not provided, the factory builds
    the real retriever when ``RAG_ENABLED=true``.
    """
    if gateway is not None:
        gw = gateway
    elif settings.llm_provider == "fake":
        gw = FakeGateway(
            resolve_after_evaluations=getattr(settings, "fake_gateway_resolve_after", 0)
        )
    else:
        tutor_model = build_chat_model(settings, settings.llm_temperature)
        judge_model = build_chat_model(
            settings, 0, model_name=getattr(settings, "judge_model", None)
        )
        topic_model = getattr(settings, "judge_model", None) or settings.llm_model
        use_groq_json_schema = (
            settings.llm_provider == "groq"
            and topic_model in _GROQ_STRICT_JSON_SCHEMA_MODELS
        )
        gw = LangChainGateway(
            tutor_model,
            judge_model,
            max_retries=getattr(settings, "llm_max_retries", 2),
            topic_extraction_method=("json_schema" if use_groq_json_schema else "function_calling"),
            topic_extraction_strict=use_groq_json_schema,
        )

    if retriever is not None:
        ret = retriever
    elif getattr(settings, "rag_enabled", False):
        ret = _build_retriever(settings, session_factory)
    else:
        ret = NullRetriever()

    return SocraticAgent(gw, ret, settings)


def _build_retriever(settings, session_factory=None):
    """Load only the dependencies used by the selected store."""
    try:
        if session_factory is None:
            from app.database.session import SessionLocal

            session_factory = SessionLocal

        if getattr(settings, "rag_backend", "faiss") == "pgvector":
            from app.rag.hosted import HostedStore

            store = HostedStore.from_settings(settings, session_factory)
        else:
            from app.rag.embeddings import get_embeddings
            from app.rag.vector_store_faiss import FaissVectorStore

            embeddings = get_embeddings(settings)
            store = FaissVectorStore(settings.faiss_index_dir, embeddings, dim=384)
        return KnowledgeRetriever(
            store=store,
            session_factory=session_factory,
            k=settings.rag_top_k,
            min_score=settings.rag_min_score,
        )
    except Exception:
        logger.exception("failed to build RAG retriever; retrieval will be reported as unavailable")
        return UnavailableRetriever()
