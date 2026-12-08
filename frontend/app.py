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

LLM_OPTIONS = {
    "local": "Local (Ollama)",
    "huggingface": "Hugging Face (Meta - Llama)",
    "anthropic": "Anthropic (Claude - Haiku)",
}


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


def render_summary(summary) -> None:
    """Short text from the LLM for numeric results. Numbers not in the results are flagged."""
    if not summary:
        return
    if "error" in summary:
        st.caption(f"Summary not available: {summary['error']}")
        return
    if not summary.get("language_ok", True):
        st.caption("Summary dropped: the model answered in another script. The tables below are the answer.")
        return
    st.write(summary["text"])
    if summary.get("unverified_numbers"):
        st.warning(
            "Not found in the results, check before you use them: "
            + ", ".join(summary["unverified_numbers"])
        )
    st.caption("The tables below are the source. The text is a summary of them.")


st.set_page_config(page_title="AI BI Agent ", page_icon="📊")
st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(to right, #ffffff, #f5ecc4);
    }
    [data-testid="stSidebar"] {
        background: linear-gradient(to right, #61acf2, #f3f2f5);
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("AI-BI Agent for Questions regarding car sales in Quebec")
st.caption( 
    "Hello I am your <b style='color:blue'>DDI_Chatbot</b> and I am here to help you find quick answers to your questions." 
    "I can help you finding the right indormation regarding policies, get Informations out of our database and give you forecasts our ML Model predicted for you "
    "</br><span style='font-size: 0.8em;'> *Demo with synthetic data. The measured limits of the agent are in docs/11.</span> ",
    unsafe_allow_html=True
)
st.sidebar.image("pictures/DDI.png", caption="DeliverDataInsights", width="content")
llm_choice = st.sidebar.selectbox(
    "Model for this question",
    options=list(LLM_OPTIONS),
    format_func=LLM_OPTIONS.get,
    index=0,
)

question = st.text_input(
    "Question",
    placeholder="e.g. What was the revenue in 2024? Which policy applies to returns?",
    max_chars=500,
)

if st.button("Ask", type="primary") and question.strip():
    try:
        response = requests.post(
            f"{API_URL}/ask",
            json={"question": question.strip(), "llm": llm_choice},
            timeout=TIMEOUT_SECONDS,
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
    st.caption(f"Answered with: {LLM_OPTIONS.get(data.get('llm'), data.get('llm'))}")
    render_summary(data.get("summary"))
    st.caption("Tools used, in call order: " + (", ".join(data["tools"]) or "none"))
    for item in data["results"]:
        render(item)