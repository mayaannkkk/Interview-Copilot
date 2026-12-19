import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import {
  PanelLeft,
  Plus,
  MessageSquare,
  Ellipsis,
  Search,
  X,
  ArrowUp,
  ArrowUpRight,
  FileText,
  MessagesSquare,
  Lightbulb,
  Upload,
  Copy,
  Check,
  Pencil,
  Trash2,
  CircleHelp,
  ChevronDown,
  Cpu,
  Sparkles,
  History,
  LoaderCircle,
} from "lucide-react";
import "./style.css";

async function readReply(response, onDelta) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done)
        throw Error(
          "Connection lost. Refresh the conversation before retrying.",
        );
      buffer += value;
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.type === "delta") onDelta(event.data);
        if (event.type === "error") throw Error(event.data);
        if (event.type === "done") return event.data;
      }
    }
  } finally {
    reader.releaseLock();
  }
}

async function api(path = "", method = "GET", body, onDelta) {
  const multipart = body instanceof FormData;
  const res = await fetch("/api/threads" + path, {
    method,
    headers: {
      ...(body && !multipart ? { "Content-Type": "application/json" } : {}),
      ...(onDelta ? { Accept: "application/x-ndjson" } : {}),
    },
    body: multipart ? body : JSON.stringify(body),
  });
  if (res.status === 204) return;
  if (
    res.ok &&
    onDelta &&
    res.headers.get("content-type")?.includes("application/x-ndjson")
  )
    return readReply(res, onDelta);
  const data = await res.json().catch(() => ({}));
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed. Check your input and retry.",
    );
  return data;
}
function Plane({ hero = false }) {
  return (
    <svg
      className={hero ? "hero" : "plane"}
      viewBox={hero ? "0 0 262 108" : "100 4 102 96"}
      aria-hidden="true"
    >
      {hero && (
        <g>
          <path
            d="M3 87C40 105 87 91 81 67C75 42 41 71 73 84Q94 92 130 66"
            fill="none"
            stroke="#aca0ed"
            strokeWidth="1.8"
            strokeDasharray="4 5"
            strokeLinecap="round"
          />
          <path
            fill="#ac93fc"
            d="M98 9q1 10 10 11-9 1-10 11-1-10-10-11 9-1 10-11M211 52q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9"
          />
          <circle cx="64" cy="36" r="3" fill="#f6b974" />
          <circle cx="188" cy="92" r="3" fill="#65c8b0" />
        </g>
      )}
      <path fill="#a792ff" d="M103 39L198 8 138 56Z" />
      <path fill="#4932bb" d="M138 56L198 8 142 90Z" />
      <path fill="#8762f5" d="M142 90L149 61 198 8Z" />
      <path fill="#6943e5" d="M149 61L198 8 179 81Z" />
    </svg>
  );
}
const cards = [
  [
    MessagesSquare,
    "Mock interview",
    "Practice one question at a time with feedback.",
    "Start a mock interview for a ",
  ],
  [
    FileText,
    "Review my résumé",
    "Find strengths and improve weak spots.",
    "Analyze my resume",
  ],
  [
    Lightbulb,
    "Interview advice",
    "Get tips for tough interview questions.",
    "How should I answer ",
  ],
];
function Home({ choose, busy }) {
  return (
    <section className="welcome">
      <Plane hero />
      <h1>What would you like to practice?</h1>
      <p>Choose a starting point or ask your own question.</p>
      <div className="cards">
        {cards.map(([Icon, title, desc, prompt], i) => (
          <button disabled={busy} key={title} onClick={() => choose(prompt, i)}>
            <span>
              <Icon size={23} />
            </span>
            <ArrowUpRight className="corner" size={18} />
            <strong>{title}</strong>
            {desc}
          </button>
        ))}
      </div>
    </section>
  );
}
function App() {
  const [info, setInfo] = useState({ threads: [] }),
    [thread, setThread] = useState(null),
    [busy, setBusy] = useState(true),
    [draft, setDraft] = useState(""),
    [search, setSearch] = useState(""),
    [error, setError] = useState(""),
    [side, setSide] = useState(innerWidth > 800),
    [menu, setMenu] = useState(""),
    [partial, setPartial] = useState(""),
    [pending, setPending] = useState(""),
    [copied, setCopied] = useState(false);
  const input = useRef(),
    bottom = useRef();
  const id = thread?.id,
    messages = thread?.messages || [],
    uploading = thread?.mode === "upload";
  async function run(fn) {
    setError("");
    setBusy(true);
    setMenu("");
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      setPartial("");
      setPending("");
    }
  }
  function activate(t) {
    setError("");
    setThread(t);
    setDraft("");
    localStorage.setItem("current", t?.id || "");
    if (innerWidth <= 800) setSide(false);
  }
  async function refresh() {
    const data = await api();
    setInfo(data);
    return data;
  }
  useEffect(() => {
    run(async () => {
      const data = await refresh();
      const old = localStorage.getItem("current");
      if (data.threads.some((t) => t.id === old))
        activate(await api("/" + old));
    });
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [thread, pending, error, partial]);
  useEffect(() => {
    const el = input.current;
    el.style.height = "auto";
    el.style.height = el.scrollHeight + "px";
  }, [draft]);
  function send(query, file) {
    if (busy || !query.trim()) return;
    setPending(query);
    setSearch("");
    run(async () => {
      let t = thread;
      if (!t) {
        t = await api("", "POST");
        setThread(t);
        localStorage.setItem("current", t.id);
        await refresh();
      }
      const data = new FormData();
      if (file) data.append("file", file);
      const updated = await api(
        "/" + t.id + (file ? "/resume?revision=" + t.revision : "/messages"),
        "POST",
        file ? data : { query, revision: t.revision },
        (delta) => setPartial((previous) => previous + delta),
      );
      setPending("");
      setThread(updated);
      setDraft("");
      await refresh();
    });
  }
  function select(prompt, i) {
    if (i === 1) send(prompt);
    else {
      setDraft(prompt);
      input.current.focus();
    }
  }
  function manage(t, remove) {
    const title = remove
      ? confirm("Permanently delete “" + t.title + "”?")
      : prompt("Conversation title", t.title)?.trim();
    if (!title) return;
    run(async () => {
      const next = await api(
        "/" + t.id,
        remove ? "DELETE" : "PATCH",
        remove ? undefined : { title },
      );
      if (id === t.id) activate(next);
      await refresh();
    });
  }
  const rows = info.threads.filter((t) =>
    (t.title + " " + t.id).toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <div
      className={"shell " + (side ? "open" : "")}
      onClick={() => menu && setMenu("")}
      onKeyDown={(e) => {
        if (e.key === "Escape") setMenu("");
      }}
    >
      {side && (
        <>
          <button
            aria-label="Close sidebar"
            className="shade"
            onClick={() => setSide(false)}
          />
          <aside>
            <div className="brand">
              <Plane />
              Interview Copilot
              <button aria-label="Hide sidebar" onClick={() => setSide(false)}>
                <PanelLeft size={18} />
              </button>
            </div>
            <button
              disabled={busy}
              className="new"
              onClick={() => {
                activate(null);
                setSearch("");
                setError("");
                input.current.focus();
              }}
            >
              <Plus size={19} />
              New conversation
            </button>
            <label className="search">
              <Search size={17} />
              <input
                placeholder="Search conversations"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              {search && (
                <button aria-label="Clear search" onClick={() => setSearch("")}>
                  <X size={15} />
                </button>
              )}
            </label>
            <h2>Conversations</h2>
            <nav>
              {!rows.length && (
                <div className="empty">
                  <History size={24} />
                  {search
                    ? "No matches found"
                    : "Your conversations will appear here."}
                </div>
              )}
              {rows.map((t) => (
                <div key={t.id}>
                  <div className={"row " + (id === t.id ? "selected" : "")}>
                    <button
                      disabled={busy}
                      title={t.title + " · " + t.id}
                      onClick={() =>
                        run(async () => activate(await api("/" + t.id)))
                      }
                    >
                      <MessageSquare size={16} />
                      <span>{t.title}</span>
                    </button>
                    <button
                      disabled={busy}
                      aria-label={"Manage " + t.title}
                      onClick={(e) => {
                        e.stopPropagation();
                        setMenu(menu === t.id ? "" : t.id);
                      }}
                    >
                      <Ellipsis size={17} />
                    </button>
                  </div>
                  {menu === t.id && (
                    <div className="actions">
                      <button onClick={() => manage(t, false)}>
                        <Pencil />
                        Rename
                      </button>
                      <button onClick={() => manage(t, true)}>
                        <Trash2 />
                        Delete
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </nav>
            <button
              className="help"
              onClick={(e) => {
                e.stopPropagation();
                setMenu(menu === "help" ? "" : "help");
              }}
            >
              <CircleHelp size={18} />
              Help & privacy
            </button>
            {menu === "help" && (
              <div className="popover">
                <b>Using Copilot</b>
                <p>
                  Type a role to practice, or ask “Review my résumé” to attach a
                  PDF. Type “end interview” to wrap up.
                </p>
                Chats are saved on the server for this browser. Groq receives
                recent context and extracted résumé text. PDFs are discarded.
                Pasted text stays in the chat. Use the ••• menu to delete a
                conversation.
              </div>
            )}
          </aside>
        </>
      )}
      <main>
        <header>
          {!side && (
            <button aria-label="Show sidebar" onClick={() => setSide(true)}>
              <PanelLeft size={19} />
            </button>
          )}
          <strong>{thread?.title || "New conversation"}</strong>
          {id && (
            <button
              className="copy"
              title={"Copy thread ID " + id}
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(id);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1600);
                } catch {
                  prompt("Thread ID", id);
                }
              }}
            >
              {copied ? <Check size={14} /> : <Copy size={14} />}
              <span>{copied ? "Copied" : id.slice(0, 8)}</span>
            </button>
          )}
          <button
            className="model"
            onClick={(e) => {
              e.stopPropagation();
              setMenu(menu === "model" ? "" : "model");
            }}
          >
            <i className={info.ready ? "ready" : ""} />
            Groq
            <ChevronDown size={15} />
          </button>
          {menu === "model" && (
            <div className="popover">
              <b>
                <Cpu size={16} /> {info.model}
              </b>
              <p>
                {info.ready
                  ? "API key configured"
                  : "Add GROQ_API_KEY to .env and restart the server for AI replies."}
              </p>
              Powered by LangGraph
            </div>
          )}
        </header>
        <div className="scroll">
          <div className="content">
            {!messages.length && !pending && (
              <Home choose={select} busy={busy} />
            )}
            {messages.map((m, i) =>
              m.role === "user" ? (
                <div key={i} className="user">
                  {m.content}
                </div>
              ) : (
                <article key={i}>
                  <b>
                    <Plane />
                    Interview Copilot
                  </b>
                  <Markdown skipHtml components={{ img: () => null }}>
                    {m.content}
                  </Markdown>
                </article>
              ),
            )}
            {pending && (
              <>
                <div className="user">{pending}</div>
                {partial ? (
                  <article aria-busy="true" className="streaming">
                    <b>
                      <Plane /> Interview Copilot
                    </b>
                    <Markdown skipHtml components={{ img: () => null }}>
                      {partial}
                    </Markdown>
                  </article>
                ) : (
                  <b className="loading">
                    <LoaderCircle size={18} />{" "}
                    {pending.startsWith("Review my uploaded")
                      ? "Reviewing résumé…"
                      : "Thinking…"}
                  </b>
                )}
              </>
            )}
            {uploading && !busy && (
              <div className="upload">
                <label>
                  <Upload size={18} />
                  Choose PDF
                  <input
                    type="file"
                    accept=".pdf,application/pdf"
                    onChange={(e) => {
                      const f = e.target.files[0];
                      e.target.value = "";
                      if (f) send("Review my uploaded résumé (PDF).", f);
                    }}
                  />
                </label>
                <span>Up to 5 MB · 10 pages</span>
                <button onClick={() => send("Cancel")}>Cancel</button>
                <small>
                  Extracted text goes to Groq. The PDF is discarded.
                </small>
              </div>
            )}
            <div ref={bottom} />
          </div>
        </div>
        <footer>
          {error && (
            <div role="alert">
              {error}
              <button aria-label="Dismiss" onClick={() => setError("")}>
                <X size={17} />
              </button>
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(draft);
            }}
          >
            <Sparkles size={20} />
            <textarea
              rows="1"
              aria-label="Message"
              ref={input}
              placeholder={
                uploading
                  ? "Paste your résumé or ask another question…"
                  : "Ask your interview coach anything…"
              }
              disabled={busy}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  send(draft);
                }
              }}
            />
            <button aria-label="Send message" disabled={busy || !draft.trim()}>
              <ArrowUp size={22} />
            </button>
          </form>
          <small>AI can make mistakes. Check important advice.</small>
        </footer>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
