"""Phase 7: Lightweight FastAPI server connecting ui/index.html to PlacementPulse."""

from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager
from threading import Lock
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.app.config import settings

_runtime_lock = Lock()


class ChatRequest(BaseModel):
    """Incoming user question payload."""

    query: str = Field(..., min_length=0, max_length=1000)


class ChatResponse(BaseModel):
    """Structured response returned to the PlacementPulse UI."""

    query: str
    status: str
    answer: str
    facts_used: list[str]
    guardrail_reason: str
    model_used: str
    latency_ms: float


def _load_json_file(filename: str) -> dict[str, Any]:
    path = settings.processed_dir / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Missing data file: {filename}")
    return json.loads(path.read_text(encoding="utf-8"))


def _company_rankings(companies: dict[str, dict[str, int]]) -> dict[str, list[dict[str, Any]]]:
    by_offers = sorted(
        companies.items(), key=lambda item: (-item[1]["total_offers"], item[0])
    )
    by_students = sorted(
        companies.items(),
        key=lambda item: (-item[1]["unique_placed_students"], item[0]),
    )
    return {
        "companies_by_offers": [
            {"company": name, "total_offers": values["total_offers"]}
            for name, values in by_offers
        ],
        "companies_by_unique_placed": [
            {"company": name, "unique_placed_students": values["unique_placed_students"]}
            for name, values in by_students
        ],
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load small dashboard assets while deferring the embedding model until chat."""
    app.state.charts_data = _load_json_file("charts.json")
    app.state.rankings_data = _load_json_file("rankings.json")
    chunks_path = settings.processed_dir / "chunks.json"
    if not chunks_path.is_file():
        raise RuntimeError("Required placement data is missing.")
    if not (settings.chroma_dir / "chroma.sqlite3").is_file():
        raise RuntimeError("The committed placement index is missing.")
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    app.state.indexed_chunks = len(chunks)
    app.state.retriever = None
    app.state.generator = None
    department_companies: dict[str, dict[str, Any]] = {}
    for chunk in chunks:
        metadata = chunk["metadata"]
        if metadata["fact_type"] != "company_branch_year":
            continue
        department = metadata["department"]
        year = metadata["academic_year"]
        company = metadata["company"]
        department_data = department_companies.setdefault(
            department, {"overall": {}, "by_year": {}}
        )
        for companies in (
            department_data["overall"],
            department_data["by_year"].setdefault(year, {}),
        ):
            counts = companies.setdefault(
                company, {"total_offers": 0, "unique_placed_students": 0}
            )
            counts["total_offers"] += int(metadata["total_offers"])
            counts["unique_placed_students"] += int(metadata["unique_placed_students"])
    app.state.department_company_rankings = {
        department: {
            "overall": _company_rankings(data["overall"]),
            "by_year": {
                year: _company_rankings(companies)
                for year, companies in data["by_year"].items()
            },
        }
        for department, data in department_companies.items()
    }
    del chunks
    yield


app = FastAPI(
    title="PlacementPulse — MIT Mysore Placement Assistant",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/")
def serve_index() -> FileResponse:
    """Serve the PlacementPulse single-page dashboard."""
    index_path = settings.base_dir / "ui" / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="ui/index.html not found")
    return FileResponse(index_path)


@app.get("/app.js")
def serve_app_script() -> FileResponse:
    """Serve the dashboard's same-origin API client."""
    app_path = settings.base_dir / "ui" / "app.js"
    if not app_path.is_file():
        raise HTTPException(status_code=404, detail="ui/app.js not found")
    return FileResponse(app_path, media_type="application/javascript")


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Provide a lightweight health response without loading the embedding model."""
    return {
        "status": "ok",
        "indexed_chunks": app.state.indexed_chunks,
    }


@app.get("/api/charts")
def get_charts() -> dict[str, Any]:
    """Return chart series, KPI totals, and top companies."""
    charts = dict(app.state.charts_data)
    rankings = app.state.rankings_data
    charts["kpis"] = {
        "total_offers": sum(item["total_offers"] for item in charts["year_totals"]),
        "unique_placed_students": sum(
            item["unique_placed_students"] for item in charts["year_totals"]
        ),
        "distinct_companies": len(rankings["overall"]["companies_by_offers"]),
        "distinct_departments": len(charts["department_trends"]),
    }
    charts["top_companies"] = rankings["overall"]["companies_by_offers"][:10]
    return charts


@app.get("/api/rankings")
def get_rankings() -> dict[str, Any]:
    """Return pre-computed company and department rankings."""
    rankings = dict(app.state.rankings_data)
    rankings["by_department"] = app.state.department_company_rankings
    return rankings


def _get_chat_runtime() -> tuple[Any, Any]:
    if app.state.retriever is None:
        with _runtime_lock:
            if app.state.retriever is None:
                from src.app.generator import PlacementGenerator
                from src.app.retriever import PlacementRetriever

                retriever = PlacementRetriever()
                if retriever.collection.count() != app.state.indexed_chunks:
                    raise RuntimeError("The placement index does not match the data.")
                app.state.retriever = retriever
                app.state.generator = PlacementGenerator()
    return app.state.retriever, app.state.generator


def _handle_chat(query: str) -> ChatResponse:
    from src.app.guardrails import check_input, verify_output
    from src.app.retriever import NOT_AVAILABLE_MSG, matching_retrieved_facts

    t0 = time.perf_counter()

    # Phase 6: Pre-retrieval input guardrail
    inp = check_input(query)
    if not inp.allowed:
        status = "not_available" if inp.reason == "unavailable_metric" else "blocked"
        return ChatResponse(
            query=query,
            status=status,
            answer=inp.reply,
            facts_used=[],
            guardrail_reason=inp.reason,
            model_used="none",
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

    # Phase 4: Deterministic hybrid retrieval
    retriever, generator = _get_chat_runtime()
    retrieval = retriever.retrieve(query, top_k=settings.retrieval_top_k)

    # Phase 5: Grounded Groq generation
    gen = generator.generate(retrieval)
    facts = [hit.document for hit in retrieval.hits]

    if gen.error:
        return ChatResponse(
            query=query,
            status="error",
            answer=gen.answer,
            facts_used=facts,
            guardrail_reason="generation_error",
            model_used=gen.model_used,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

    # Phase 6: Post-LLM output guardrail
    out = verify_output(gen.answer, retrieval)
    used_retrieved_facts = False
    if not out.passed:
        fallback_hits = matching_retrieved_facts(retrieval)
        if fallback_hits:
            fallback_answer = "\n".join(hit.document for hit in fallback_hits)
            fallback_out = verify_output(fallback_answer, retrieval)
            if fallback_out.passed:
                out = fallback_out
                used_retrieved_facts = True

    if not retrieval.matched or not out.passed or out.answer == NOT_AVAILABLE_MSG:
        return ChatResponse(
            query=query,
            status="not_available",
            answer=out.answer,
            facts_used=facts,
            guardrail_reason=out.reason,
            model_used=gen.model_used,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

    return ChatResponse(
        query=query,
        status="ok",
        answer=out.answer,
        facts_used=facts,
        guardrail_reason="retrieved_facts_fallback" if used_retrieved_facts else "ok",
        model_used="retrieved_facts" if used_retrieved_facts else gen.model_used,
        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
    )


@app.post("/chat", response_model=ChatResponse)
@app.post("/api/chat", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest) -> ChatResponse:
    """Run the full Phase 6 → Phase 4 → Phase 5 → Phase 6 pipeline."""
    return _handle_chat(payload.query)
