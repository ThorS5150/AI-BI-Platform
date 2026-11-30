"""FastAPI app for the agent. Start from the repository root:

    uvicorn api.main:app --reload

Endpoints:
- GET  /health  -> {"status": "ok"}
- POST /ask     -> {"question": ..., "tools": [...], "results": [...]}
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from dotenv import load_dotenv

load_dotenv()

from api.service import ask, build_agent  # noqa: E402

app = FastAPI(title="AI BI Agent API")

_graph = None


def get_graph():
    """Build the agent once, on the first question. Index, model and warehouse are loaded here."""
    global _graph
    if _graph is None: # if there is no graph, than build one accordingly
        from api.databricks_runner import databricks_runner
        from modules.llm.factory import get_llm
        from modules.rag.retriever import Retriever

        _graph = build_agent(databricks_runner(), Retriever(), get_llm())
    return _graph


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.get("/health")
def health():
    return {"status": "ok"}

# Starting point for question through the Chatbot
@app.post("/ask")
def ask_question(body: AskRequest):
    try:
        graph = get_graph() # builds and returns graph
    except Exception as error:
        # Only the error type is returned, so no paths, hosts or tokens leak to the client.
        raise HTTPException(status_code=503, detail=f"Agent not available: {type(error).__name__}")
    return ask(graph, body.question)