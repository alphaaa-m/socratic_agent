from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

from app.agents.factory import _build_retriever
from app.rag.evaluation import (
    SUBJECT_HINT_ALIASES,
    evaluate_gold_set,
    format_report,
    load_catalog,
)
from app.rag.retriever import KnowledgeRetriever


class MockRetriever:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def retrieve(self, subject_id, query):
        self.calls.append((subject_id, query))
        return self.responses[query]


def test_load_catalog_reads_active_subjects_and_indexed_document_subjects():
    subject_id = UUID("00000000-0000-0000-0000-000000000005")
    active_subject = SimpleNamespace(id=subject_id, name="Physics", is_active=True)
    db = Mock()
    db.scalars.side_effect = [[active_subject], [subject_id]]

    @contextmanager
    def session_factory():
        yield db

    subjects, indexed_subject_ids = load_catalog(session_factory)

    assert subjects == [active_subject]
    assert indexed_subject_ids == {str(subject_id)}
    subject_query, document_query = [str(call.args[0]).lower() for call in db.scalars.call_args_list]
    assert "subjects.is_active is true" in subject_query
    assert "knowledge_documents.status" in document_query
    assert "distinct" in document_query
    db.commit.assert_not_called()


def test_gold_evaluation_maps_subject_and_checks_chunks_case_insensitively():
    physics_id = UUID("00000000-0000-0000-0000-000000000001")
    subjects = [SimpleNamespace(id=physics_id, name="Physics", is_active=True)]
    retriever = MockRetriever(
        {
            "Newton's law": ([SimpleNamespace(content="Newton's second law is F = ma.")], "ok"),
            "gravity": ([SimpleNamespace(content="Mass attracts mass.")], "ok"),
        }
    )
    created = []

    report = evaluate_gold_set(
        {
            "queries": [
                {
                    "id": 5,
                    "query": "Newton's law",
                    "expected_chunk_contains": "newton",
                    "subject_hint": "physics",
                },
                {
                    "id": 6,
                    "query": "gravity",
                    "expected_chunk_contains": "Newton",
                    "subject_hint": "PHYSICS",
                },
            ]
        },
        subjects,
        {str(physics_id)},
        lambda: created.append(retriever) or retriever,
        top_k=3,
    )

    assert [result.outcome for result in report.results] == ["hit", "miss"]
    assert retriever.calls == [(str(physics_id), "Newton's law"), (str(physics_id), "gravity")]
    assert created == [retriever]
    assert report.hit_count == 1
    assert report.evaluated_count == 2
    assert report.hit_percentage == 50
    assert report.results[0].rank == 1
    assert report.results[0].reciprocal_rank == 1.0
    assert report.results[1].rank is None
    assert report.results[1].reciprocal_rank == 0.0
    assert report.mrr == 0.5
    output = format_report(report)
    assert "Hit@3: 1/2 (50.0%)" in output
    assert "MRR: 0.500" in output


def test_all_gold_subject_aliases_resolve_to_active_database_subject_ids():
    expected_aliases = {
        "data structures": "DSA",
        "algorithms": "DSA",
        "mathematics": "Basic Mathematics",
        "programming": "Python",
        "ai": "Machine Learning",
    }
    assert SUBJECT_HINT_ALIASES == expected_aliases

    subject_names = ["DSA", "Basic Mathematics", "Python", "Machine Learning", "Physics", "OOP", "Databases"]
    subjects = [
        SimpleNamespace(id=UUID(int=index), name=name, is_active=True)
        for index, name in enumerate(subject_names, start=1)
    ]
    subjects_by_name = {subject.name: subject for subject in subjects}
    queries = []
    expected_calls = []
    for index, (hint, target) in enumerate(expected_aliases.items(), start=1):
        query = f"alias query {index}"
        gold_hint = hint.replace(" ", "_")
        queries.append({"query": query, "subject_hint": gold_hint, "expected_chunk_contains": "answer"})
        expected_calls.append((str(subjects_by_name[target].id), query))

    # These gold hints match catalog names directly, without using an alias.
    for index, (hint, target) in enumerate(
        (("physics", "Physics"), ("oop", "OOP"), ("databases", "Databases")),
        start=6,
    ):
        query = f"direct query {index}"
        queries.append({"query": query, "subject_hint": hint, "expected_chunk_contains": "answer"})
        expected_calls.append((str(subjects_by_name[target].id), query))

    retriever = MockRetriever({query[1]: ([], "empty") for query in expected_calls})
    report = evaluate_gold_set(
        {"queries": queries},
        subjects,
        {str(subject.id) for subject in subjects},
        lambda: retriever,
        top_k=4,
    )

    assert [result.outcome for result in report.results] == ["miss"] * len(queries)
    assert retriever.calls == expected_calls


def test_gold_evaluation_skips_unmapped_and_unindexed_queries_without_retriever():
    physics_id = UUID("00000000-0000-0000-0000-000000000002")
    subjects = [SimpleNamespace(id=physics_id, name="physics", is_active=True)]

    def unexpected_retriever():
        raise AssertionError("The retrieval pipeline should not start for skipped queries.")

    report = evaluate_gold_set(
        {
            "queries": [
                {
                    "id": 1,
                    "query": "Find biology notes",
                    "expected_chunk_contains": "cell",
                    "subject_hint": "biology",
                },
                {
                    "id": 2,
                    "query": "Newton's law",
                    "expected_chunk_contains": "Newton",
                    "subject_hint": "physics",
                },
                {
                    "id": 3,
                    "query": "What is machine learning?",
                    "expected_chunk_contains": "machine learning",
                    "subject_hint": "ai",
                },
            ]
        },
        subjects,
        set(),
        unexpected_retriever,
        top_k=4,
    )

    assert [result.outcome for result in report.results] == ["skipped", "skipped", "skipped"]
    assert "No active subject matches" in report.results[0].reason
    assert "no indexed documents" in report.results[1].reason
    assert "alias target 'Machine Learning'" in report.results[2].reason
    assert report.skipped_count == 3
    assert report.hit_percentage is None
    assert report.mrr is None
    output = format_report(report)
    assert "SKIPPED (biology)" in output
    assert "Hit@4: 0/0 (n/a); MRR: n/a; skipped: 3/3" in output


def test_mrr_uses_the_rank_of_the_first_relevant_chunk_across_queries():
    subject_id = UUID("00000000-0000-0000-0000-000000000006")
    subjects = [SimpleNamespace(id=subject_id, name="Physics", is_active=True)]
    retriever = MockRetriever(
        {
            "rank two": (
                [
                    SimpleNamespace(content="Unrelated opening."),
                    SimpleNamespace(content="Newton's second law."),
                ],
                "ok",
            ),
            "miss": ([SimpleNamespace(content="Nothing useful.")], "ok"),
        }
    )

    report = evaluate_gold_set(
        {
            "queries": [
                {"query": "rank two", "expected_chunk_contains": "newton", "subject_hint": "physics"},
                {"query": "miss", "expected_chunk_contains": "gravity", "subject_hint": "physics"},
            ]
        },
        subjects,
        {str(subject_id)},
        lambda: retriever,
        top_k=4,
    )

    assert report.results[0].rank == 2
    assert report.results[0].reciprocal_rank == 0.5
    assert report.mrr == 0.25


def test_gold_evaluation_skips_ambiguous_subject_names():
    duplicate_id = UUID("00000000-0000-0000-0000-000000000003")
    subjects = [
        SimpleNamespace(id=duplicate_id, name="DSA", is_active=True),
        SimpleNamespace(id=UUID("00000000-0000-0000-0000-000000000004"), name="dsa", is_active=True),
    ]

    report = evaluate_gold_set(
        {
            "queries": [
                {
                    "query": "linked list",
                    "expected_chunk_contains": "linked list",
                    "subject_hint": "data_structures",
                }
            ]
        },
        subjects,
        {str(duplicate_id)},
        lambda: None,
        top_k=4,
    )

    assert report.results[0].outcome == "skipped"
    assert "multiple active subjects" in report.results[0].reason


def test_retriever_factory_uses_configured_top_k_with_mocked_embeddings():
    embeddings = object()
    store = Mock()
    store.search.return_value = []
    settings = SimpleNamespace(
        faiss_index_dir="unused",
        rag_top_k=7,
        rag_min_score=0.35,
    )

    with (
        patch("app.rag.embeddings.get_embeddings", return_value=embeddings) as get_embeddings,
        patch("app.rag.vector_store_faiss.FaissVectorStore", return_value=store) as vector_store,
    ):
        retriever = _build_retriever(settings, session_factory=Mock())
        assert isinstance(retriever, KnowledgeRetriever)
        chunks, status = retriever.retrieve_subject("subject-id", "test query")

    get_embeddings.assert_called_once_with(settings)
    vector_store.assert_called_once_with("unused", embeddings, dim=384)
    store.search.assert_called_once_with("subject-id", "test query", 7)
    assert chunks == []
    assert status == "empty"
