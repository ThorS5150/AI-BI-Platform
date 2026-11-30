"""LangGraph wiring: router -> tool calls -> end.

The tools are injected as a dict of callables that take the question. The adapters that
turn a question into tool arguments (KPI name, year, keys) are not part of this version.
Requires langgraph (see requirements.txt).
"""
from typing import Callable, TypedDict

from langgraph.graph import END, StateGraph

from .router import MAX_TOOL_CALLS, route


class AgentState(TypedDict): # Structure or type of information for the langgraph when running through this graph
    question: str
    pending: list[str]
    results: dict
    calls: int


def build_graph(tools: dict[str, Callable[[str], object]]):
    """Compile the agent graph. Every name returned by route() must be a key of tools."""
    
    def router_node(state: AgentState) -> dict:
        return {"pending": route(state["question"]), "results": {}, "calls": 0} # calls route funtion in router.py module

    def tool_node(state: AgentState) -> dict:
        if not state["pending"] or state["calls"] >= MAX_TOOL_CALLS:
            return {"pending": []}
        name, rest = state["pending"][0], state["pending"][1:]
        result = tools[name](state["question"])
        return {
            "pending": rest,
            "results": {**state["results"], name: result},
            "calls": state["calls"] + 1,
        }
    # construct the graph
    graph = StateGraph(AgentState) # build a new StateGraph sicne we are using a State Object for the graph (class AgentState)
    graph.add_node("router", router_node) # add a first node (function router_node) to the graph
    graph.add_node("tool", tool_node) # add a second node (function tool_node) to the graph which is called in sequence of the graph.invoke method
    graph.set_entry_point("router") # set router as START Node
    graph.add_edge("router", "tool") # connect the nodes 
    graph.add_conditional_edges("tool", lambda s: "tool" if s["pending"] else END) # go to the next tool or END  
    return graph.compile() # compiled grapgh as return to main.py  