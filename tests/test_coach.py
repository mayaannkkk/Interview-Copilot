from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.agents import model
from app.main import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("COACH_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("GROQ_API_KEY", "testing")
    with TestClient(app) as c:
        c.calls = []

        def answer(messages):
            c.calls.append(messages)
            return SimpleNamespace(
                text="general" if "Classify" in messages[0][1] else "Coach reply"
            )

        monkeypatch.setattr(model, "client", lambda: SimpleNamespace(invoke=answer))
        yield c


def create(c):
    return "/api/threads/" + c.post("/api/threads").json()["id"]


def send(c, path, text, rev=0):
    return c.post(path + "/messages", json={"query": text, "revision": rev})


def pdf():
    writer = PdfWriter()
    page = writer.add_blank_page(400, 400)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 300 Td (Private project details) Tj ET")
    page[NameObject("/Contents")] = stream
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.mark.parametrize(
    "query", ["Analyze my resume", "Please review my résumé", "Can you check my CV?"]
)
def test_request_and_cancel(client, query):
    a = create(client)
    assert send(client, a, query).json()["mode"] == "upload"
    assert client.get(a).json()["mode"] == "upload"
    assert send(client, a, "cancel", 1).json()["mode"] == "cancel"
    assert not client.calls


def test_upload(client):
    a, b = create(client), create(client)
    send(client, a, "Analyze my resume for a Python role")

    def upload(path, rev, data):
        return client.post(
            path + f"/resume?revision={rev}",
            files={"file": ("demo.pdf", data, "application/pdf")},
        )

    assert upload(b, 0, pdf()).status_code == 409
    assert upload(a, 1, b"fake").status_code == 422
    assert upload(a, 1, b"%PDF-" + b"x" * 5242880).status_code == 422
    assert client.get(a).json()["mode"] == "upload"
    result = upload(a, 1, pdf())
    assert result.json()["mode"] == "resume_analysis"
    assert "Private project details" in str(client.calls[-1])
    assert "Python role" in str(client.calls[-1])
    assert "Private project details" not in result.text
    assert upload(a, 2, pdf()).status_code == 409


def test_context(client):
    a, b = create(client), create(client)
    assert (
        send(client, a, "Mock interview for Python").json()["mode"] == "mock_interview"
    )
    send(client, b, "Help with SQL")
    assert "Python" not in str(client.calls[-1])
    assert send(client, a, "My answer is 3", 1).json()["mode"] == "mock_interview"
    assert "Python" in str(client.calls[-1]) and "SQL" not in str(client.calls[-1])
    assert send(client, a, "end interview", 2).json()["mode"] == "general"
    assert send(client, a, "stale", 2).status_code == 409


def test_privacy(client):
    a = create(client)
    with TestClient(app) as other:
        assert other.get(a).status_code == 404
        assert other.delete(a).status_code == 404
        assert other.get("/api/threads").json()["threads"] == []
    assert (
        client.patch(a, json={"title": "My practice"}).json()["title"] == "My practice"
    )
    assert client.delete(a).status_code == 204
    assert client.get(a).status_code == 404


def test_missing_key(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    a = create(client)
    assert send(client, a, "Help me").status_code == 503
    assert client.get(a).json()["messages"] == []


def test_advice_and_paste(client):
    a = create(client)
    assert send(client, a, "How do I review my resume?").json()["mode"] == "general"
    assert send(client, a, "Analyze my resume", 1).json()["mode"] == "upload"
    assert (
        send(
            client, a, "Skills: SQL\nEducation: College\nProjects: Sales forecast", 2
        ).json()["mode"]
        == "resume_analysis"
    )


@pytest.mark.parametrize(
    "query",
    [
        "Don't review my resume",
        "What tools can review my resume?",
        "How can I review my CV myself?",
        "Give me résumé writing tips",
    ],
)
def test_no_picker_for_advice(client, query):
    assert send(client, create(client), query).json()["mode"] == "general"


def test_groq_client_can_initialize(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "offline-test")
    model.client.cache_clear()
    try:
        assert model.client().model_name == model.model_name()
    finally:
        model.client.cache_clear()


@pytest.mark.parametrize("kind", ["advice", "mock", "pdf", "cancel", "failure"])
def test_streaming(client, monkeypatch, kind):
    import json

    def stream(messages):
        yield SimpleNamespace(text="Hello")
        if kind == "failure":
            raise RuntimeError("private provider details")
        yield SimpleNamespace(text=" résumé\n")
        yield SimpleNamespace(text="🌟")

    monkeypatch.setattr(
        model,
        "client",
        lambda: SimpleNamespace(
            invoke=lambda messages: SimpleNamespace(text="general"), stream=stream
        ),
    )
    path = create(client)
    revision = 0
    if kind in {"pdf", "cancel"}:
        send(client, path, "Analyze my resume")
        revision = 1
    headers = {"Accept": "application/x-ndjson"}
    if kind == "pdf":
        res = client.post(
            path + "/resume?revision=1",
            headers=headers,
            files={"file": ("test.pdf", pdf(), "application/pdf")},
        )
    else:
        query = {"mock": "Interview me", "cancel": "cancel"}.get(
            kind, "Give me resume tips"
        )
        res = client.post(
            path + "/messages",
            headers=headers,
            json={"query": query, "revision": revision},
        )
    events = [json.loads(line) for line in res.iter_lines()]
    saved = client.get(path).json()
    if kind == "failure":
        assert [e["type"] for e in events] == ["delta", "error"]
        assert "private provider" not in res.text
        assert saved["messages"] == []
        return
    assert events[-1] == {"type": "done", "data": saved}
    assert saved["revision"] == revision + 1
    assert len(saved["messages"]) == 2 * (revision + 1)
    if kind == "cancel":
        assert len(events) == 1
    else:
        assert [e["data"] for e in events[:-1]] == ["Hello", " résumé\n", "🌟"]
        assert saved["messages"][-1]["content"] == "Hello résumé\n🌟"
