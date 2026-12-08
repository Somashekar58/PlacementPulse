"""Phase 2 tests: deterministic statistical fact-sentence chunking and ChromaDB metadata safety."""

from __future__ import annotations

import json

from src.app.config import settings
from src.ingest.chunk_data import build_fact_chunks


def test_build_fact_chunks_outputs_and_strategy() -> None:
    report = build_fact_chunks()

    assert report["chunking_strategy"] == "hybrid_atomic_fact_sentence"
    assert report["embedding_model"] == "BAAI/bge-small-en-v1.5"
    assert report["total_chunks"] > 500
    assert report["max_words_per_chunk"] <= 200

    chunks_path = settings.processed_dir / "chunks.json"
    facts_path = settings.processed_dir / "facts.jsonl"
    rankings_path = settings.processed_dir / "rankings.json"
    charts_path = settings.processed_dir / "charts.json"
    report_path = settings.processed_dir / "chunking_report.json"
    assert chunks_path.is_file()
    assert facts_path.is_file()
    assert rankings_path.is_file()
    assert charts_path.is_file()
    assert report_path.is_file()

    # Sum of department offers must equal year total for every year
    rankings = json.loads(rankings_path.read_text(encoding="utf-8"))
    cleaning_report = json.loads(
        (settings.processed_dir / "cleaning_report.json").read_text(encoding="utf-8")
    )
    for yr, yr_stats in cleaning_report["year_summary"].items():
        dept_sum = sum(
            d["total_offers"] for d in rankings["by_year"][yr]["departments_by_offers"]
        )
        assert dept_sum == yr_stats["total_offers"], yr


def test_chunks_chromadb_safe_metadata_and_no_pii() -> None:
    chunks = json.loads(
        (settings.processed_dir / "chunks.json").read_text(encoding="utf-8")
    )
    seen_ids: set[str] = set()
    allowed_types = (str, int, float, bool)

    for chunk in chunks:
        cid = chunk["chunk_id"]
        assert cid not in seen_ids
        seen_ids.add(cid)

        doc = chunk["document"]
        assert isinstance(doc, str) and len(doc.strip()) > 10
        assert "student_uid" not in doc

        meta = chunk["metadata"]
        for k, v in meta.items():
            assert v is not None, f"None metadata value for {k} in {cid}"
            assert isinstance(v, allowed_types), f"Invalid metadata type for {k}: {type(v)}"


def test_all_required_fact_types_and_totals_match_cleaning_report() -> None:
    chunks = json.loads(
        (settings.processed_dir / "chunks.json").read_text(encoding="utf-8")
    )
    cleaning_report = json.loads(
        (settings.processed_dir / "cleaning_report.json").read_text(encoding="utf-8")
    )

    fact_types = {c["metadata"]["fact_type"] for c in chunks}
    assert fact_types == {
        "overall_summary",
        "year_summary",
        "top_recruiters",
        "branch_overall",
        "branch_trend",
        "branch_year",
        "company_overall",
        "company_year",
        "company_branch_year",
        "dataset_meta",
    }

    overall = [c for c in chunks if c["metadata"]["fact_type"] == "overall_summary"]
    assert len(overall) == 1
    assert overall[0]["metadata"]["total_offers"] == cleaning_report["total_clean_offers"]
    assert (
        overall[0]["metadata"]["unique_placed_students"]
        == cleaning_report["total_unique_placed_students"]
    )
