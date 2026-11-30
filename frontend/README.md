# Frontend

Streamlit page for questions to the agent. It calls the FastAPI endpoint `/ask` only (docs/02, build step 3).

## Start
Two terminals, both from the repository root:

```
uvicorn api.main:app --reload
streamlit run frontend/app.py
```

The page opens at http://localhost:8501.

## Configuration
- `AGENT_API_URL` (optional, in `.env`): address of the API. Default `http://127.0.0.1:8000`.

## Screenshots for the project documentation
Save screenshots of the answer, the sources and the generated SQL to `docs/screenshots/`. Use the Windows Snipping Tool (Win + Shift + S).