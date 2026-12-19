from langgraph.graph import END, StateGraph

from app.agents.general_agent import general_agent
from app.agents.interviewer import interviewer_node
from app.agents.planner import planner_node
from app.agents.resume_agent import resume_agent
from app.schemas.state import InterviewState

builder = StateGraph(InterviewState)
builder.add_node("planner", planner_node)
builder.set_entry_point("planner")
for name, node in [
    ("resume", resume_agent),
    ("interview", interviewer_node),
    ("general", general_agent),
]:
    builder.add_node(name, node)
    builder.add_edge(name, END)
builder.add_conditional_edges(
    "planner",
    lambda s: s["route"],
    {
        "upload": "resume",
        "cancel": "resume",
        "resume_analysis": "resume",
        "mock_interview": "interview",
        "general": "general",
    },
)
graph = builder.compile()
