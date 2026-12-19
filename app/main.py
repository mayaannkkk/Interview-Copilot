import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.model import CoachError, model_name
from app.graph.workflow import graph
from app.tools.resume_tool import LIMIT, extract_resume_text

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
app = FastAPI(title="Interview Copilot")


@contextmanager
def database():
    db = sqlite3.connect(os.getenv("COACH_DB") or ROOT / "coach.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS threads(
            id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
            messages TEXT DEFAULT '[]', mode TEXT DEFAULT 'general',
            revision INTEGER DEFAULT 0, updated TEXT DEFAULT (strftime('%Y-%m-%d %H:%M:%f','now')))""")
            yield db
    finally:
        db.close()


@app.middleware("http")
async def session(request: Request, call_next):
    token = request.cookies.get("coach_session")
    request.state.owner = token or secrets.token_urlsafe(32)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        if not token:
            response.set_cookie(
                "coach_session",
                request.state.owner,
                max_age=31536000,
                httponly=True,
                samesite="strict",
                secure=request.url.scheme == "https",
            )
    return response


@app.get("/api/threads")
def index(request: Request):
    with database() as db:
        rows = db.execute(
            "SELECT id,title,updated FROM threads WHERE owner=? ORDER BY updated DESC,rowid DESC",
            (request.state.owner,),
        ).fetchall()
    return {
        "threads": [dict(r) for r in rows],
        "model": model_name(),
        "ready": bool(os.getenv("GROQ_API_KEY")),
    }


@app.get("/api/threads/{tid}")
def read(tid: str, request: Request):
    with database() as db:
        row = db.execute(
            "SELECT id,title,messages,mode,revision FROM threads WHERE id=? AND owner=?",
            (tid, request.state.owner),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Conversation not found.")
    return {**dict(row), "messages": json.loads(row["messages"])}


@app.post("/api/threads")
def create(request: Request):
    tid = str(uuid4())
    with database() as db:
        db.execute(
            "INSERT INTO threads(id,owner,title) VALUES(?,?,?)",
            (tid, request.state.owner, "New conversation"),
        )
    return read(tid, request)


@app.delete("/api/threads/{tid}")
def delete(tid: str, request: Request):
    with database() as db:
        if not db.execute(
            "DELETE FROM threads WHERE id=? AND owner=?", (tid, request.state.owner)
        ).rowcount:
            raise HTTPException(404, "Conversation not found.")
    return Response(status_code=204)


class Rename(BaseModel):
    title: str = Field(min_length=1, max_length=80)


@app.patch("/api/threads/{tid}")
def rename(tid: str, body: Rename, request: Request):
    if not body.title.strip():
        raise HTTPException(422, "Enter a title.")
    with database() as db:
        db.execute(
            "UPDATE threads SET title=?,revision=revision+1 WHERE id=? AND owner=?",
            (body.title.strip(), tid, request.state.owner),
        )
    return read(tid, request)


def turn(thread, request, query, revision, document=None):
    if revision != thread["revision"]:
        raise HTTPException(409, "Conversation changed. Refresh before retrying.")
    streaming = "application/x-ndjson" in request.headers.get("accept", "")
    state = {
        "query": query,
        "history": thread["messages"],
        "mode": thread["mode"],
        "document": document or "",
        "streaming": streaming,
    }
    config = {"configurable": {"thread_id": thread["id"]}}
    if streaming:
        return StreamingResponse(
            stream_turn(thread, request, state, config),
            media_type="application/x-ndjson",
            headers={
                "X-Accel-Buffering": "no",
                "Cache-Control": "no-store, no-transform",
            },
        )
    try:
        result = graph.invoke(state, config=config)
    except CoachError as exc:
        raise HTTPException(503, str(exc)) from None
    return save_turn(thread, request, query, result)


def event(kind, value):
    return json.dumps({"type": kind, "data": value}, ensure_ascii=False) + "\n"


def stream_turn(thread, request, state, config):
    result = {}
    try:
        for kind, value in graph.stream(
            state, config=config, stream_mode=["custom", "values"]
        ):
            if kind == "custom":
                yield event("delta", value)
            elif kind == "values":
                result = value
        if not result.get("response"):
            raise CoachError("No response received. Please retry.")
        saved = save_turn(thread, request, state["query"], result)
        yield event("done", saved)
    except CoachError as exc:
        yield event("error", str(exc))
    except HTTPException as exc:
        yield event("error", exc.detail)
    except Exception:  # noqa: BLE001 - do not expose provider or database details
        yield event(
            "error", "Stream interrupted. Refresh the conversation before retrying."
        )


def save_turn(thread, request, query, result):
    history = thread["messages"]
    tid = thread["id"]
    revision = thread["revision"]
    route = result["route"]
    title = thread["title"]
    if not history and title == "New conversation":
        title = (
            "Résumé review"
            if route in ("upload", "resume_analysis")
            else " ".join(query.split())[:58]
        )
    history.extend(
        [
            {"role": "user", "content": query},
            {"role": "assistant", "content": result["response"], "route": route},
        ]
    )
    with database() as db:
        changed = db.execute(
            """UPDATE threads SET messages=?,title=?,mode=?,revision=revision+1,
            updated=strftime('%Y-%m-%d %H:%M:%f','now') WHERE id=? AND owner=? AND revision=?""",
            (json.dumps(history), title, route, tid, request.state.owner, revision),
        ).rowcount
        if not changed:
            raise HTTPException(409, "Conversation changed. Refresh before retrying.")
    return read(tid, request)


class Chat(BaseModel):
    query: str = Field(min_length=1, max_length=24000)
    revision: int


@app.post("/api/threads/{tid}/messages")
def chat(tid: str, body: Chat, request: Request):
    if not body.query.strip():
        raise HTTPException(422, "Enter a message.")
    return turn(read(tid, request), request, body.query.strip(), body.revision)


@app.post("/api/threads/{tid}/resume")
def upload(tid: str, revision: int, file: UploadFile, request: Request):
    thread = read(tid, request)
    if thread["mode"] != "upload":
        raise HTTPException(409, "Ask for a résumé review first.")
    try:
        document = extract_resume_text(file.file.read(LIMIT + 1))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return turn(thread, request, "Review my uploaded résumé (PDF).", revision, document)


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="web")
