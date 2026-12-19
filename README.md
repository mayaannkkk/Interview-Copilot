# Interview Copilot

Mayank Goyal · Agentic Interview Coach · 0.2

## Start on Windows

Extract the ZIP into a new folder. Install Python 3.12 or 3.13 with the Python launcher. Run **start.cmd**. On first run, enter your Groq API key in the new .env file, save and close Notepad. Wait for the server to start, then open http://127.0.0.1:8000. Stop it with Ctrl+C. The launcher installs dependencies with pip and requires internet access. Keep .env private.

Alternatively, with uv installed, run these commands in PowerShell from the extracted project folder. Skip the copy step if .env already exists.

```powershell
Copy-Item .env.example .env
notepad .env
uv run --locked uvicorn app.main:app --port 8000
```

On Linux or macOS, copy .env.example to .env, edit it, then run the same uv command. To use pip, install requirements.txt in a virtual environment and run python -m uvicorn app.main:app. If port 8000 is occupied, use --port 8001 and open the matching URL.

The React build is included. No Node server is required. The original Streamlit entry point, its dev container and the stateless POST /chat endpoint have been retired. This version needs a Python web server. It does not update the existing Streamlit deployment.

## Try it

- Choose Mock interview, complete the prompt with a role such as ML engineer, and send. Answer a question, ask for feedback, then type “end interview”. Request a list explicitly if you want several questions at once.
- Start a new conversation and ask “Analyze my resume for a data science internship”. Upload a selectable-text PDF or paste the text. Cancel closes the prompt. Questions like “How can I improve my CV?” go to advice. Ambiguous wording may require Groq to classify intent.
- Search titles or UUIDs in the sidebar. Click the ID beside the active title to copy the full UUID. Use the three dots to rename or delete. A new chat gets an ID on first send. Refresh to reload changes made in a different tab.
- The model indicator shows whether a key is configured. It does not test key validity. The default model is openai/gpt-oss-120b. Set GROQ_MODEL to a model available to your account and restart if needed.

## Architecture and privacy

FastAPI serves static/ and /api/threads from one origin. See /docs for the API. Keep the session cookie on all requests. POST /api/threads creates a thread. POST /api/threads/{id}/messages accepts JSON with query and revision (initially 0). For a pending review, POST multipart field file to /api/threads/{id}/resume?revision=1 using the current revision. Conflicting edits return 409.

SQLite is the source of history. The API passes the UUID as LangGraph configurable.thread_id and injects thread history into each invocation. There is no separate graph checkpointer. The planner selects a résumé, interview or general node. The model receives at most 16 previous messages and 16,000 previous characters, plus the current request. The full visible conversation persists across restarts in coach.sqlite3. Set COACH_DB to override the path.

The app discards the uploaded PDF after processing. Extracted text goes to Groq. Follow-ups use the saved review, so re-upload if the coach needs details omitted from it. Pasted text and model replies are stored in plain text. Use only documents you have permission to process. PDF limits are 5 MB, 10 pages and 24,000 extracted characters. Image-only and encrypted files need a new export or pasted text.

This is a local, single-server app. A one-year HttpOnly browser cookie identifies a workspace. Clearing cookies loses access, and anyone using the same browser profile can read those chats. Use the same hostname each time. Before public deployment, add authenticated accounts, per-user authorization, HTTPS, request and rate limits, PDF processing isolation, and appropriate storage protection and retention. Use a persistent volume for SQLite. Never commit .env or chat databases.

## Development

Run `uv run --locked python -m pytest -q` for offline API and graph tests with simulated model replies. For a live smoke test, send a practice prompt and confirm the coach refers to your answer in a follow-up. Model quality and availability depend on Groq.

Edit frontend/main.jsx or frontend/style.css, then run `npm ci` and `npm run build` inside frontend with Node 22 or 24. Refresh the browser. The bundled files in static/ should ship with the Python code. The Manrope font license and third-party notices are included.

## Streaming update

To upgrade from v2, stop the old server, extract this release to a separate directory and copy your existing .env and coach.sqlite3 into the new project root. If using COACH_DB, keep the same database path. Start on the same hostname with the same browser profile. Hard refresh once to load the updated JavaScript.

React requests application/x-ndjson through the Accept header on both POST endpoints for messages and PDF reviews. FastAPI forwards LangGraph custom events from ChatGroq.stream. Only answer text is streamed. Planner classification stays internal. The browser renders Markdown as chunks arrive. Each line contains type and data. A delta holds text, done holds the saved thread, and error holds a safe message. The server saves only complete turns. Upload prompts and cancellations return a single done event. Other API clients still receive ordinary JSON by default. If behind a reverse proxy, disable response buffering for these endpoints.
