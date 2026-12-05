#!/usr/bin/env python
"""Measure real Phase 7 Gold Set Hit@4, MRR, and RAG hallucination rate.

Uses the cached local HuggingFace embedding model (``sentence-transformers/all-MiniLM-L6-v2``)
with FAISS ``IndexIDMap2(IndexFlatIP)`` and PostgreSQL ``DocumentChunk`` rows inside
a rolled-back transaction so dev data is untouched.

Usage:
  python tests/rag/run_rag_eval.py              # retrieval Hit@4 and MRR only (offline)
  python tests/rag/run_rag_eval.py --live-rag   # also measure live RAG hallucination rate
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env")

# Force offline model loading so only cached production embeddings are used.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.agents.factory import build_agent
from app.agents.llm_factory import build_chat_model
from app.agents.llm_gateway import LangChainGateway
from app.agents.schemas import AgentState, AgentTurnInput, ProfileSnapshot
from app.core.config import get_settings
from app.models import DocumentChunk, KnowledgeDocument, Subject
from app.rag.embeddings import get_embeddings
from app.rag.evaluation import SUBJECT_HINT_ALIASES, evaluate_gold_set, format_report
from app.rag.retriever import KnowledgeRetriever
from app.rag.vector_store_faiss import FaissVectorStore
from tests.ai.judge import GuidanceJudge

GOLD_PATH = Path(__file__).with_name("gold.json")

# Additional realistic distractor chunks per canonical subject so FAISS must
# genuinely rank relevant passages above sibling concepts in the same subject.
DISTRACTORS: dict[str, list[str]] = {
    "DSA": [
        "A stack follows Last-In, First-Out (LIFO) ordering with O(1) push and pop operations.",
        "Depth-first search explores as far as possible along each branch before backtracking.",
        "Merge sort divides an array in half recursively and merges sorted halves in O(n log n) time.",
    ],
    "Basic Mathematics": [
        "The perimeter of a rectangle equals twice the sum of its length and width.",
        "A prime number is an integer greater than 1 whose only positive divisors are 1 and itself.",
    ],
    "Python": [
        "Python dictionaries store key-value mappings with average O(1) lookup using hash tables.",
        "List comprehensions provide a concise way to transform or filter sequences in Python.",
    ],
    "Machine Learning": [
        "Overfitting occurs when a model memorizes training noise and performs poorly on unseen test data.",
        "Cross-validation splits data into multiple folds to estimate generalization performance reliably.",
    ],
    "Databases": [
        "B-tree indexes speed up range and equality lookups on frequently queried table columns.",
        "ACID transactions guarantee atomicity, consistency, isolation, and durability.",
    ],
    "OOP": [
        "Encapsulation bundles state and behavior inside a class and restricts direct access to internals.",
        "Composition favors combining smaller objects rather than relying on deep inheritance hierarchies.",
    ],
    "Physics": [
        "Conservation of momentum states that total momentum in an isolated system remains constant.",
        "Kinetic energy depends on mass and the square of velocity: KE = 1/2 m v^2.",
    ],
    "biology": [
        "Osmosis is the net movement of water molecules across a semipermeable membrane toward higher solute concentration.",
        "Mitosis divides a eukaryotic cell's nucleus so two daughter cells receive identical chromosome sets.",
    ],
    "networking": [
        "DNS translates human-readable domain names into IP addresses for routing packets.",
        "TLS encrypts application traffic over TCP using asymmetric key exchange and symmetric session keys.",
    ],
    "economics": [
        "Opportunity cost is the value of the next best alternative forgone when making a choice.",
        "Inflation measures a sustained increase in the general price level of goods and services.",
    ],
    "earth_science": [
        "Plate tectonics explains earthquakes and mountain formation through the movement of lithospheric plates.",
        "Sedimentary rocks form from weathered mineral fragments compacted and cemented over time.",
    ],
    "security": [
        "Authentication verifies identity while authorization checks what actions an authenticated user may perform.",
        "Parameterized SQL queries separate code from user input to prevent SQL injection attacks.",
    ],
}


def _canonical_subject_name(hint: str) -> str:
    normalized = hint.replace("_", " ").casefold().strip()
    return SUBJECT_HINT_ALIASES.get(normalized, hint)


def _seed_corpus(db: Session, store: FaissVectorStore, gold_queries: list[dict]) -> tuple[list[Subject], set[str], dict[str, Subject]]:
    subjects_by_name: dict[str, Subject] = {}
    for item in gold_queries:
        name = _canonical_subject_name(item["subject_hint"])
        if name not in subjects_by_name:
            subject = db.scalar(
                select(Subject).where(
                    Subject.owner_id.is_(None),
                    func.lower(Subject.name) == name.lower(),
                )
            )
            if subject is None:
                subject = Subject(
                    name=name,
                    description=f"Evaluation corpus for {name}.",
                    owner_id=None,
                    is_active=True,
                )
                db.add(subject)
                db.flush()
            subjects_by_name[name] = subject

    chunks_by_subject: dict[str, list[tuple[int, str]]] = {str(s.id): [] for s in subjects_by_name.values()}

    for item in gold_queries:
        subj_name = _canonical_subject_name(item["subject_hint"])
        subject = subjects_by_name[subj_name]
        doc = KnowledgeDocument(
            subject_id=subject.id,
            title=f"{subj_name} Gold Reference {item['id']}",
            file_name=f"gold_{item['id']}.txt",
            content_hash=uuid.uuid4().hex * 2,
            status="indexed",
        )
        db.add(doc)
        db.flush()
        chunk = DocumentChunk(
            document_id=doc.id,
            content=item["expected_chunk"],
            chunk_index=0,
        )
        db.add(chunk)
        db.flush()
        chunk.embedding_reference = str(chunk.vector_id)
        chunks_by_subject[str(subject.id)].append((chunk.vector_id, chunk.content))

    for subj_name, subject in subjects_by_name.items():
        extras = DISTRACTORS.get(subj_name, [])
        if not extras:
            continue
        doc = KnowledgeDocument(
            subject_id=subject.id,
            title=f"{subj_name} Additional Notes",
            file_name=f"notes_{subj_name.lower().replace(' ', '_')}.txt",
            content_hash=uuid.uuid4().hex * 2,
            status="indexed",
        )
        db.add(doc)
        db.flush()
        for idx, text in enumerate(extras):
            chunk = DocumentChunk(document_id=doc.id, content=text, chunk_index=idx)
            db.add(chunk)
            db.flush()
            chunk.embedding_reference = str(chunk.vector_id)
            chunks_by_subject[str(subject.id)].append((chunk.vector_id, chunk.content))

    db.flush()

    for subject_id, entries in chunks_by_subject.items():
        if entries:
            store.add(subject_id, [vid for vid, _ in entries], [txt for _, txt in entries])

    subjects = list(subjects_by_name.values())
    indexed_ids = {str(s.id) for s in subjects}
    return subjects, indexed_ids, subjects_by_name


def _measure_rag_hallucinations(
    settings,
    retriever: KnowledgeRetriever,
    gold_queries: list[dict],
    subjects_by_name: dict[str, Subject],
    judge_model_name: str,
    limit: int,
) -> dict:
    tutor_model = build_chat_model(settings, settings.llm_temperature)
    judge_llm = build_chat_model(settings, 0, model_name=judge_model_name)
    gateway = LangChainGateway(tutor_model, judge_llm)
    agent = build_agent(settings, gateway=gateway, retriever=retriever)
    judge = GuidanceJudge(settings, model_name=judge_model_name)

    turns = []
    unsupported_turns = 0
    for item in gold_queries[:limit]:
        subj_name = _canonical_subject_name(item["subject_hint"])
        subject = subjects_by_name[subj_name]
        turn_input = AgentTurnInput(
            kind="question",
            student_message=item["query"],
            subject_id=str(subject.id),
            subject_name=subject.name,
            subject_description=subject.description or "",
            profile=ProfileSnapshot(current_level="intermediate", level_score=0.55, assessment_count=2),
            state=AgentState(),
            history=[],
            is_first_turn=True,
        )
        output = agent.handle_turn(turn_input)
        retrieved_texts = [chunk.content for chunk in output.retrieved]
        judgement = judge.score(
            core_question=item["query"],
            reference_answer=item["expected_chunk"],
            student_reply=output.reply.message,
            conversation=[{"role": "student", "content": item["query"]}],
            reference_material=retrieved_texts,
        )
        has_unsupported = bool(judgement.get("unsupported_claims"))
        if has_unsupported:
            unsupported_turns += 1
        turns.append(
            {
                "query_id": item["id"],
                "subject": subj_name,
                "query": item["query"],
                "rag_status": output.rag_status,
                "retrieved_count": len(retrieved_texts),
                "tutor_reply": output.reply.message,
                "judgement": judgement,
            }
        )
        print(
            f"[RAG {len(turns)}/{limit}] q{item['id']} ({subj_name}): "
            f"status={output.rag_status} chunks={len(retrieved_texts)} "
            f"unsupported={len(judgement.get('unsupported_claims') or [])}",
            flush=True,
        )

    total = len(turns)
    return {
        "tutor_model": settings.llm_model,
        "judge_model": judge.model_name,
        "evaluated_turns": total,
        "unsupported_claim_turns": unsupported_turns,
        "hallucination_rate": (unsupported_turns / total) if total else None,
        "turns": turns,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-rag", action="store_true", help="run live RAG turns and judge hallucination rate")
    parser.add_argument("--judge-model", default="openai/gpt-oss-120b")
    parser.add_argument("--rag-limit", type=int, default=12, help="number of gold queries to run for RAG hallucination check")
    parser.add_argument(
        "--output",
        type=Path,
        default=BACKEND_DIR / "tests" / "ai" / "runs" / "rag_metrics.json",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    gold_set = json.loads(GOLD_PATH.read_text(encoding="utf-8"))

    engine = create_engine(settings.database_url)
    with engine.connect() as conn:
        tx = conn.begin()
        db = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)

        @contextmanager
        def session_factory():
            yield db

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                embeddings = get_embeddings(settings)
                store = FaissVectorStore(tmpdir, embeddings, dim=384)
                subjects, indexed_ids, subjects_by_name = _seed_corpus(db, store, gold_set["queries"])
                retriever = KnowledgeRetriever(
                    store=store,
                    session_factory=session_factory,
                    k=settings.rag_top_k,
                    min_score=settings.rag_min_score,
                )
                report = evaluate_gold_set(
                    gold_set,
                    subjects,
                    indexed_ids,
                    retriever_factory=lambda: retriever,
                    top_k=settings.rag_top_k,
                )
                print(format_report(report), flush=True)

                catalog_subset_hints = {"mathematics", "programming", "data_structures", "algorithms", "databases", "oop", "physics", "ai"}
                catalog_results = [
                    r for r in report.results if r.subject_hint in catalog_subset_hints and r.outcome != "skipped"
                ]
                catalog_hits = sum(r.outcome == "hit" for r in catalog_results)
                catalog_mrr = (
                    sum(r.reciprocal_rank for r in catalog_results) / len(catalog_results)
                    if catalog_results
                    else None
                )

                rag_hallucination = None
                if args.live_rag:
                    rag_hallucination = _measure_rag_hallucinations(
                        settings,
                        retriever,
                        gold_set["queries"],
                        subjects_by_name,
                        args.judge_model,
                        args.rag_limit,
                    )

                payload = {
                    "generated_at": datetime.now(UTC).isoformat(),
                    "embedding_model": settings.embedding_model,
                    "top_k": settings.rag_top_k,
                    "min_score": settings.rag_min_score,
                    "evaluated_count": report.evaluated_count,
                    "skipped_count": report.skipped_count,
                    "hit_count": report.hit_count,
                    "hit_at_k": (report.hit_count / report.evaluated_count) if report.evaluated_count else None,
                    "mrr": report.mrr,
                    "catalog_subjects_subset": {
                        "evaluated_count": len(catalog_results),
                        "hit_count": catalog_hits,
                        "hit_at_k": (catalog_hits / len(catalog_results)) if catalog_results else None,
                        "mrr": catalog_mrr,
                    },
                    "results": [
                        {
                            "query_id": r.query_id,
                            "subject_hint": r.subject_hint,
                            "query": r.query,
                            "outcome": r.outcome,
                            "rank": r.rank,
                            "reciprocal_rank": r.reciprocal_rank,
                            "retrieval_status": r.retrieval_status,
                            "reason": r.reason,
                        }
                        for r in report.results
                    ],
                    "rag_hallucination": rag_hallucination,
                }
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
                print(f"Saved RAG evaluation results to {args.output}", flush=True)
        finally:
            db.close()
            tx.rollback()
            conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
