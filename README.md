# AI Business Intelligence Platform

A chat agent that answers questions about car sales data. It runs on a Databricks Gold layer
(synthetic data) and lets you choose the LLM: a local model (Ollama), Hugging Face
(Llama 3.3 70B) or Anthropic (Claude Haiku).
 <img src="pictures/ai-bi-demo.gif" alt="Chatbot demo: KPI, RAG, forecast and Power BI views" width="1200" height="800">
## What's in it

- **LangGraph agent:** a StateGraph with a router node, a tool node and a limit of 4 tool calls per question.
- **Four tools:** KPI (fixed SQL), forecast (batch table), RAG (policy documents) and SQL (LLM-written, guarded).
- **Routing:** a keyword router, frozen and tested on its own test set, plus entity, filter and city detection in the adapter.
- **Three LLM providers** behind one interface, selectable in the Streamlit app.
- **Guarded SQL route:** read-only allowlist of 7 Gold tables, shape rules, one retry with the rejection reason.
- **Evaluation:** SQL runs on a 10-question set, city KPIs on a 204-case set, both checked against Databricks reference values.
- **Tests:** 115 pytest tests covering the guard, routing, adapters, summary and providers.
- **Docker setup:** API and web as separate containers, models cached in a volume.

## What it does

- **KPI questions** (units, revenue, discount, conversion) use fixed, tested SQL.
- **City questions** use a fixed template per KPI. The city comes from a list of 17 cities.
- **Filter questions** (month, quarter, weekday, model, brand) go to the guarded SQL route.
  The model writes the SQL, a read-only guard checks it, and it runs on Databricks.
- **Forecast questions** use the weekly batch forecast (186 series x 12 weeks, per dealer and model).
  Model and week filters go to the SQL route.
- **Policy questions** use a RAG index over the policy documents.

## How an answer is checked

1. The guard allows only one SELECT on an allowlist of Gold tables. No writes, no CTEs.
2. Window functions and nested aggregates are rejected before they run. The model gets one retry with the reason.
3. Numbers in the summary are compared with the query result. Numbers that do not appear in the result are flagged.
4. Key results were checked by hand in Databricks (see the evaluation log in `docs/11_agent_evaluation.md`).

## Skills demonstrated

**Agent and LLM engineering**
- ***LangGraph***: StateGraph with router and tool nodes, loop limit on tool calls
- Multi-provider ***LLM integration*** (Ollama, Hugging Face, Anthropic) behind one interface
- ***Prompt design*** with explicit rules, refusal conditions and a retry with the rejection reason
- Routing design: keyword router, entity, filter and city detection, with tests per route
- ***RAG*** over policy documents with a score threshold (no source, no answer)

**Data science and machine learning**
- Weekly demand forecast per dealer and model (186 series, 12 weeks), trained offline and scored in batch
- Model registry with a champion alias: scoring notebooks load the champion, not a fixed version
- Forecast output written as a Gold table with model version, run ID and timestamp for traceability
- Sentence embeddings for the RAG index, with a similarity threshold to avoid answers without a source
- Evaluation of the agent on measured error classes, not only on overall accuracy
- Documented open points for the forecast: censored demand, seasonal naive baseline, model signature
- ***Python, pandas and NumPy*** for data preparation and analysis (notebooks)
- ***LightGBM***: one global demand model across 186 dealer-model series, Poisson objective for unit counts
- Baseline comparison: 8-week moving average, evaluated with WAPE at model and dealer-model level
- ***MLflow***: model registry with a champion alias for the forecast
- ***scikit-learn*** for model and metric work
- ***Sentence embeddings (sentence-transformers)*** and a **FAISS vector index for RAG***
- ***PySpark and Delta Lake*** for the Gold layer on ***Databricks***
- ***Great Expectations*** for data quality checks in the pipeline
- ***Power BI*** on the same Gold tables for reporting

**Data and SQL**
- Dimensional model work on a Gold layer: fact and dimension joins, correct join paths
- Text-to-SQL with a read-only guard: single SELECT, table allowlist, shape rules
- ***KPI*** definitions as fixed SQL, including weighted ratios instead of averages of averages
- ***Databricks / Spark SQL, Power BI reports*** on the same Gold tables
- Batch ***forecasting*** output in a table, served to the agent with filters

**Software engineering**
- ***FastAPI*** backend with typed requests, error handling and health endpoint
- ***Streamlit*** frontend with provider selection and summary rendering
- ***Docker*** Compose setup with separate API and web containers and a model cache volume
- Python packaging, environment config via `.env`, secrets kept out of the repo

**Quality and evaluation**
- ***Test*** suite with fakes for the LLM and Spark (115 pytest tests, no model or cluster needed)
- ***Evaluation*** runs with fixed test sets (SQL, entities, 204 city cases) and reference values from Databricks
- ***Error classification*** (refusal, guard, Spark error, wrong value) and tracking across runs
- Summary check: numbers in the answer are compared with the query result

**Governance and documentation**
- Model card with measured limits and known failure modes
- Design notes per component, decisions recorded with dates
- Explicit scope statements: synthetic data, no production monitoring


## Known limits

- Local model (Ollama): some answers still have wrong values. Shape rules do not catch them.
- Forecast: the batch forecast has no live run. Weeks are mapped by calendar rule
  (the Nth Monday of the month), which is a decision, not a fact from the data.
- The forecast table is per dealer. City totals sum all dealers in the city.
- No production monitoring, access roles or cost figures. This is a portfolio project.
- Synthetic data only.

## Run it

Requirements: Python 3.11+, Docker Desktop (optional), an Anthropic and/or Hugging Face key, a Databricks token.

1. Copy `.env.example` to `.env` and fill in the keys. `.env` is in `.gitignore` and never committed.
2. Local API:
