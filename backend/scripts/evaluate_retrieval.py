#!/usr/bin/env python
"""Run the Phase 7 retrieval gold-set evaluation using local resources only."""

import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env")

# Do not let model initialization download weights or contact a hosted service.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from app.agents.factory import _build_retriever
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.rag.evaluation import evaluate_gold_set, format_report, load_catalog


def main() -> None:
    gold_path = BACKEND_DIR / "tests" / "rag" / "gold.json"
    with gold_path.open(encoding="utf-8") as gold_file:
        gold_set = json.load(gold_file)

    settings = get_settings()
    subjects, indexed_subject_ids = load_catalog(SessionLocal)
    report = evaluate_gold_set(
        gold_set,
        subjects,
        indexed_subject_ids,
        retriever_factory=lambda: _build_retriever(settings, SessionLocal),
        top_k=settings.rag_top_k,
    )
    print(format_report(report))


if __name__ == "__main__":
    main()
