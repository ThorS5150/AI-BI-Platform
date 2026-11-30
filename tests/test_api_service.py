"""Tests for the API payloads and the ask() helper. No FastAPI, LangGraph or Databricks needed."""
from dataclasses import dataclass

import pytest

from api.service import ask, to_payload


@dataclass
class FakeAnswer:
    text: str
    sources: list
    found: bool


class FakeGraph:
    def __init__(self):
        self.states = []

    def invoke(self, state):
        self.states.append(state)
        return {"results": {"kpi": [{"value": 1}], "rag": FakeAnswer("Yes.", ["policy.md 1.2"], True)}}


def test_dataclass_result_is_expanded():
    payload = to_payload("rag", FakeAnswer("Yes.", ["policy.md 1.2"], True))
    assert payload == {"tool": "rag", "text": "Yes.", "sources": ["policy.md 1.2"], "found": True}


def test_dict_result_gets_tool_key():
    assert to_payload("sql", {"rows": [], "sql": "SELECT 1"}) == {"tool": "sql", "rows": [], "sql": "SELECT 1"}


def test_list_result_becomes_rows():
    assert to_payload("forecast", ({"units": 5},)) == {"tool": "forecast", "rows": [{"units": 5}]}


def test_ask_passes_initial_state_and_keeps_call_order():
    graph = FakeGraph()
    out = ask(graph, "What is the return policy?")
    assert graph.states == [{"question": "What is the return policy?", "pending": [], "results": {}, "calls": 0}]
    assert out["question"] == "What is the return policy?"
    assert out["tools"] == ["kpi", "rag"]
    assert out["results"][1] == {"tool": "rag", "text": "Yes.", "sources": ["policy.md 1.2"], "found": True}


def test_api_rejects_empty_question():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.main import app

    client = TestClient(app)
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x" * 501}).status_code == 422