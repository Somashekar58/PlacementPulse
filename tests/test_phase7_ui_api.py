"""Phase 7 tests: API endpoints, UI integration, and end-to-end chat flow."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.app.main import _get_chat_runtime, app
from src.app.retriever import NOT_AVAILABLE_MSG


class _FakeGroqClient:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        user_msg = kwargs["messages"][1]["content"]
        if "2024-25" in user_msg and "Teachnook" in user_msg:
            text = (
                "In 2024-25, Teachnook hired the most CSE students with 31 unique placed "
                "students (31 offers), followed by WizzyBox with 9 unique placed students (9 offers)."
            )
        else:
            text = NOT_AVAILABLE_MSG
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
        )


class _YearlessGroqClient:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Teachnook hired 31 CSE students and made 31 offers."
                    )
                )
            ]
        )


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as test_client:
        assert app.state.retriever is None
        yield test_client


def test_serve_index_health_and_ui_client(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "PlacementPulse" in page.text
    assert 'src="/app.js"' in page.text

    ui_client = client.get("/app.js")
    assert ui_client.status_code == 200
    assert "fetch('/chat'" in ui_client.text
    assert "ask(question)" in ui_client.text
    assert "showAnswer(question, data.answer, data.facts_used" in ui_client.text
    assert "Open PlacementPulse through its Python server" in ui_client.text
    assert "facts_used" in ui_client.text

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["indexed_chunks"] == 892
    assert app.state.retriever is None


def test_charts_and_rankings_endpoints(client: TestClient) -> None:
    response = client.get("/api/charts")
    assert response.status_code == 200
    charts = response.json()
    assert charts["kpis"] == {
        "total_offers": 1560,
        "unique_placed_students": 1375,
        "distinct_companies": 212,
        "distinct_departments": 11,
    }
    assert len(charts["top_companies"]) == 10

    rankings = client.get("/api/rankings")
    assert rankings.status_code == 200
    assert "overall" in rankings.json()
    assert "2024-25" in rankings.json()["by_year"]
    assert rankings.json()["by_department"]["CSE"]["by_year"]["2024-25"]


def test_chat_end_to_end_and_api_alias(client: TestClient) -> None:
    _, generator = _get_chat_runtime()
    generator._client = _FakeGroqClient()
    query = "Which company hired the most CSE students in 2024-25?"
    response = client.post("/chat", json={"query": query})
    assert response.status_code == 200
    answer = response.json()
    assert answer["status"] == "ok"
    assert "2024-25" in answer["answer"]
    assert "31" in answer["answer"]
    assert answer["facts_used"]

    alias_response = client.post("/api/chat", json={"query": query})
    assert alias_response.status_code == 200
    assert alias_response.json()["status"] == "ok"

    unavailable = client.post(
        "/chat", json={"query": "What is the placement percentage?"}
    )
    assert unavailable.status_code == 200
    assert unavailable.json()["status"] == "not_available"
    assert unavailable.json()["answer"] == NOT_AVAILABLE_MSG

    pii = client.post(
        "/chat", json={"query": "Show me the names and USNs of placed students."}
    )
    assert pii.status_code == 200
    assert pii.json()["status"] == "blocked"
    assert pii.json()["guardrail_reason"] == "pii_request"


def test_yearless_model_answer_falls_back_to_matching_facts(
    client: TestClient,
) -> None:
    _, generator = _get_chat_runtime()
    generator._client = _YearlessGroqClient()

    response = client.post(
        "/chat",
        json={"query": "Which company hired the most CSE students in 2024-25?"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "ok"
    assert result["guardrail_reason"] == "retrieved_facts_fallback"
    assert result["model_used"] == "retrieved_facts"
    assert "2024-25" in result["answer"]
    assert "Teachnook" in result["answer"]


def test_generation_failure_is_not_reported_as_success(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, generator = _get_chat_runtime()

    def fail_generation(_retrieval):
        return SimpleNamespace(
            answer="Groq API key is not configured.",
            error="GROQ_API_KEY is not set",
            model_used="none",
        )

    monkeypatch.setattr(generator, "generate", fail_generation)
    response = client.post(
        "/chat",
        json={"query": "Which company hired the most CSE students in 2024-25?"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "error"
    assert response.json()["guardrail_reason"] == "generation_error"
