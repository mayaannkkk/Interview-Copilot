@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || py -3.13 -m venv .venv || python -m venv .venv || goto fail
)
if not exist .env (
  copy .env.example .env >nul
  echo Enter your Groq API key after GROQ_API_KEY=, save the file and close Notepad.
  start /wait notepad.exe .env
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
echo Open http://127.0.0.1:8000 in your browser once the server starts.
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
:fail
pause
