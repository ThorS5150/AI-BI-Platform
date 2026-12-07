"""FastAPI app for the agent. Start from the repository root:

    uvicorn api.main:app --reload

Endpoints:
- GET  /health  -> {"status": "ok"}
- POST /ask     -> {"question": ..., "llm": ..., "tools": [...], "results": [...], "summary": ...}
  "llm" is optional: 'local', 'huggingface' or 'anthropic'. Without it, LLM_PROVIDER from .env is used.
  "summary" is a short text from the numeric results, written by the same LLM. Its numbers are checked.
"""
import logging

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from dotenv import load_dotenv

load_dotenv()

from api.service import ask, build_agent  # noqa: E402
from modules.agents.summary import should_summarize, summarize  # noqa: E402
from modules.llm.factory import PROVIDERS, get_llm, resolve_provider  # noqa: E402

app = FastAPI(title="AI BI Agent API")
logger = logging.getLogger(__name__)

# One LLM client and one compiled agent per provider. The retriever and the warehouse runner are shared.
_llms: dict[str, object] = {}
_graphs: dict[str, object] = {}
_shared: dict[str, object] = {}


def get_llm_for(provider: str):
    """The LLM client for a provider, created on first use."""
    if provider not in _llms:
        _llms[provider] = get_llm(provider)
    return _llms[provider]


def get_graph(provider: str):
    """Build the agent for a provider on the first question that asks for it."""
    if provider not in _graphs:
        from api.databricks_runner import databricks_runner
        from modules.rag.retriever import Retriever

        if not _shared:
            # Index and warehouse are loaded once, on the first question of any provider.
            _shared["run"] = databricks_runner()
            _shared["retriever"] = Retriever()
        _graphs[provider] = build_agent(
            _shared["run"], _shared["retriever"], get_llm_for(provider)
        )
    return _graphs[provider]


def make_summary(provider: str, question: str, results: list[dict]):
    """Short text from the numeric results. A failure here does not fail the answer."""
    if not should_summarize(results):
        return None
    try:
        return summarize(get_llm_for(provider), question, results)
    except Exception as error:
        logger.exception("Summary failed (provider %s)", provider)
        return {"error": type(error).__name__}


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    llm: str | None = Field(default=None, pattern="^(" + "|".join(PROVIDERS) + ")$")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask_question(body: AskRequest):
    provider = resolve_provider(body.llm)
    try:
        graph = get_graph(provider)
    except Exception as error:
        # Only the error type is returned, so no paths, hosts or tokens leak to the client.
        raise HTTPException(status_code=503, detail=f"Agent not available: {type(error).__name__}")
    try:
        result = ask(graph, body.question)
    except Exception as error:
        # The traceback goes to the server log. The client gets only the error type.
        logger.exception("Agent run failed (provider %s)", provider)
        raise HTTPException(status_code=500, detail=f"Agent error: {type(error).__name__}")
    result["llm"] = provider
    result["summary"] = make_summary(provider, body.question, result["results"])
    return result