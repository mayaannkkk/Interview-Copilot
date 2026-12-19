import os
from functools import lru_cache

from langchain_groq import ChatGroq
from langgraph.config import get_stream_writer


def model_name():
    return os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"


class CoachError(Exception):
    pass


@lru_cache
def client():
    return ChatGroq(model=model_name(), temperature=0.2, timeout=45, max_retries=1)


def ask(system, state, question=None):
    if not os.getenv("GROQ_API_KEY"):
        raise CoachError(
            "Add GROQ_API_KEY to .env and restart the server to enable AI replies."
        )
    messages = [("system", system)]
    remaining = 16000
    context = []
    for item in reversed(state.get("history", [])[-16:]):
        content = item["content"][:remaining]
        context.append((item["role"], content))
        remaining -= len(content)
        if remaining <= 0:
            break
    messages.extend(reversed(context))
    messages.append(("user", question or state["query"]))
    try:
        # The planner has no route yet. Never show its classification to the user.
        if state.get("streaming") and state.get("route"):
            emit = get_stream_writer()
            parts = []
            for chunk in client().stream(messages):
                if chunk.text:
                    parts.append(chunk.text)
                    emit(chunk.text)
            result = "".join(parts).strip()
        else:
            result = client().invoke(messages).text.strip()
    except Exception:  # noqa: BLE001 - keep provider details out of chat
        raise CoachError(
            "Groq could not respond. Check the API key, model and rate limits, then retry."
        ) from None
    if not result:
        raise CoachError("The coach returned an empty reply. Please retry.")
    return result
