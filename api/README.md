# API

FastAPI endpoints for questions to the agent (docs/02, build step 2).

## Endpoints
- `GET /health`: returns `{"status": "ok"}`.
- `POST /ask`: body `{"question": "..."}` (1 to 500 characters). Returns the question, the tools that ran in call order, and one result per tool. A result from the policy search has `text`, `sources` and `found`. A SQL result has `rows`, `sql`, or an `error` (`no_sql`, `guard`, `spark`).

## Start
From the repository root:

```
uvicorn api.main:app --reload
```

The agent is built on the first question, not at start-up. If it cannot be built, `/ask` returns 503 with the error type only.

## Configuration (.env, git-ignored)
- `DATABRICKS_HOST`: workspace host name, without `https://`.
- `DATABRICKS_HTTP_PATH`: HTTP path of the SQL warehouse.
- `DATABRICKS_TOKEN`: personal access token. Never commit it or paste it into a chat.
- `LLM_PROVIDER`: `local` (Ollama) or `huggingface`, see `modules/llm/factory.py`.

## Limits
- Each SQL statement opens its own Databricks connection. This is simple, but slow.
- The policy search needs the FAISS index at `INDEX_DIR` in `modules/rag/retriever.py`. Build it first (see docs/08).
- Results are demo output. Read docs/11 for the measured limits before using any answer.