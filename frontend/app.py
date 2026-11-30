"""Streamlit page for the agent. Calls the FastAPI endpoint only.

Start the API first, then the page, both from the repository root:

    uvicorn api.main:app --reload
    streamlit run frontend/app.py

AGENT_API_URL (optional, in .env) changes the API address. Default: http://127.0.0.1:8000
"""
import os

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("AGENT_API_URL", "http://127.0.0.1:8000")
TIMEOUT_SECONDS = 120


def render(item: dict) -> None:
    """Show one tool result. Each key is shown only if the result has it."""
    st.subheader(f"Tool: {item['tool']}")
    if "error" in item:
        st.error(f"{item['error']}: {item.get('message', '')}")
    if "text" in item:
        if item.get("found", True):
            st.write(item["text"])
        else:
            st.warning(item["text"])
        if item.get("sources"):
            st.caption("Sources: " + ", ".join(item["sources"]))
    if "sql" in item:
        st.caption("Generated SQL (checked by the guard before it ran):")
        st.code(item["sql"], language="sql")
    if "rows" in item:
        st.dataframe(item["rows"])


st.set_page_config(page_title="AI BI Agent", page_icon="📊")
st.title("AI BI Agent")
st.caption(
    "Demo with synthetic data. The measured limits of the agent are in docs/11. "
    "Check important numbers before you use them."
)

question = st.text_input(
    "Question",
    placeholder="e.g. What was the revenue in 2024? Which policy applies to returns?",
    max_chars=500,
)

if st.button("Ask", type="primary") and question.strip():
    try:
        response = requests.post(
            f"{API_URL}/ask", json={"question": question.strip()}, timeout=TIMEOUT_SECONDS
        )
    except requests.RequestException:
        st.error(
            "The API is not reachable. Start it with: uvicorn api.main:app --reload"
        )
        st.stop()

    if response.status_code != 200:
        try:
            detail = response.json().get("detail", "unknown error")
        except ValueError:
            detail = "unknown error"
        st.error(f"API error {response.status_code}: {detail}")
        st.stop()

    data = response.json()
    st.caption("Tools used, in call order: " + (", ".join(data["tools"]) or "none"))
    for item in data["results"]:
        render(item)