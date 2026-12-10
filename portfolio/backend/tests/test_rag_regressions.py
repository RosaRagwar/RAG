"""Regression tests for the portfolio assistant; never call external AI providers."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app import routes
from app.rag import service


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as test_client:
        yield test_client


def test_missing_api_key_fails_closed(monkeypatch):
    monkeypatch.setattr(service.settings, "ai_api_key", "")
    builder = Mock()
    monkeypatch.setattr(service, "build_retriever", builder)
    with pytest.raises(service.RAGUnavailable):
        service.PortfolioRAG().initialize()
    builder.assert_not_called()


def test_partial_initialization_is_not_published(monkeypatch):
    monkeypatch.setattr(service.settings, "ai_api_key", "synthetic-test-key")
    retriever = Mock()
    monkeypatch.setattr(service, "build_retriever", lambda: retriever)
    llm = Mock()
    constructor = Mock(side_effect=[RuntimeError("synthetic failure"), llm])
    monkeypatch.setattr(service, "ChatOpenAI", constructor)
    instance = service.PortfolioRAG()
    with pytest.raises(RuntimeError):
        instance.initialize()
    assert not instance.initialized
    assert instance.retriever is None
    assert instance.llm is None
    instance.initialize()
    assert instance.initialized
    assert instance.retriever is retriever
    assert instance.llm is llm


def test_concurrent_initialization_builds_once(monkeypatch):
    monkeypatch.setattr(service.settings, "ai_api_key", "synthetic-test-key")
    builder = Mock(return_value=Mock())
    constructor = Mock(return_value=Mock())
    monkeypatch.setattr(service, "build_retriever", builder)
    monkeypatch.setattr(service, "ChatOpenAI", constructor)
    instance = service.PortfolioRAG()
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: instance.initialize(), range(16)))
    builder.assert_called_once()
    constructor.assert_called_once()


def test_empty_retrieval_does_not_generate(monkeypatch):
    monkeypatch.setattr(service.settings, "ai_api_key", "synthetic-test-key")
    retriever = Mock()
    retriever.invoke.return_value = []
    llm = Mock()
    monkeypatch.setattr(service, "build_retriever", lambda: retriever)
    monkeypatch.setattr(service, "ChatOpenAI", lambda **kwargs: llm)
    answer = service.PortfolioRAG().answer("unknown")
    assert answer == {"response": "The information is unavailable.", "sources": []}
    llm.invoke.assert_not_called()


def test_chat_adapter_returns_answer_and_sources(client, monkeypatch):
    chat = Mock(return_value={"response": "synthetic answer", "sources": [{"source": "example.md"}]})
    monkeypatch.setattr(routes.ai_service, "chat", chat)
    response = client.post("/api/chat", json={"message": " example "})
    assert response.status_code == 200
    assert response.json()["sources"] == [{"source": "example.md"}]
    chat.assert_called_once_with("example")


@pytest.mark.parametrize("message", ["", "   ", "x" * 2001])
def test_invalid_input_never_calls_provider(client, monkeypatch, message):
    chat = Mock()
    monkeypatch.setattr(routes.ai_service, "chat", chat)
    assert client.post("/api/chat", json={"message": message}).status_code == 422
    chat.assert_not_called()


def test_chat_unavailable_returns_503(client, monkeypatch):
    monkeypatch.setattr(
        routes.ai_service, "chat", Mock(side_effect=service.RAGUnavailable("internal detail"))
    )
    response = client.post("/api/chat", json={"message": "example"})
    assert response.status_code == 503
    assert "internal detail" not in response.text


def test_readiness_missing_configuration(client, monkeypatch, tmp_path):
    monkeypatch.setattr(routes.settings, "ai_api_key", "")
    monkeypatch.setattr(routes, "KNOWLEDGE_DIR", tmp_path)
    assert client.get("/api/ready").status_code == 503


def test_readiness_local_dependencies_only(client, monkeypatch, tmp_path):
    monkeypatch.setattr(routes.settings, "ai_api_key", "synthetic-test-key")
    (tmp_path / "example.md").write_text("synthetic knowledge")
    monkeypatch.setattr(routes, "KNOWLEDGE_DIR", tmp_path)
    response = client.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "scope": "local_dependencies"}


def test_readiness_database_failure(client, monkeypatch):
    monkeypatch.setattr(routes, "engine", SimpleNamespace(connect=Mock(side_effect=SQLAlchemyError("synthetic failure"))))
    assert client.get("/api/ready").status_code == 503
