"""Turn agent results into JSON-ready payloads.

No FastAPI or LangGraph import at module level, so this file can be tested on its own.
"""
from dataclasses import asdict, is_dataclass
from modules.agents.adapters import make_tools
from modules.agents.graph import build_graph


def to_payload(tool: str, value) -> dict:
    """One tool result as a dict with a 'tool' key. Dataclasses (RAG answers) are expanded."""
    if is_dataclass(value):
        return {"tool": tool, **asdict(value)}
    if isinstance(value, dict):
        return {"tool": tool, **value}
    return {"tool": tool, "rows": list(value)}


def ask(graph, question: str) -> dict:
    """Run the graph once. Results come back in call order."""
    state = graph.invoke({"question": question, "pending": [], "results": {}, "calls": 0}) # calls the graph with the AgentType Object and calls the router_node() function
    results = state["results"]
    return {
        "question": question,
        "tools": list(results.keys()),
        "results": [to_payload(name, value) for name, value in results.items()],
    }


def build_agent(run, retriever, llm):
    """Compile the graph with the real tools. Imports are local, so tests need no LangGraph."""
    return build_graph(make_tools(run, retriever, llm))