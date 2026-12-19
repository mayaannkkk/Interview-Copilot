from typing import TypedDict


class InterviewState(TypedDict, total=False):
    streaming: bool
    query: str
    history: list[dict]
    mode: str
    document: str
    route: str
    response: str
