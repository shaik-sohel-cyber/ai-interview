# Development & Run Instructions

Quick steps to run the project locally, test the new publish endpoint, and debug common issues.

Prerequisites
- Python 3.10+ (Windows: use `python -m venv venv`)
- Node 18+ / npm
- Git

Backend (Windows PowerShell)

```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt

# Set LiveKit env vars (example values live in .env.example)
$env:LIVEKIT_URL='wss://jobgenesis-gf8nzx3p.livekit.cloud'
$env:LIVEKIT_API_KEY='YOUR_KEY'
$env:LIVEKIT_API_SECRET='YOUR_SECRET'

# Start API server
.\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Frontend

```bash
cd frontend
npm install
npm run dev -- --host
# Opens on http://localhost:5173 (or next available port)
```

Publish an interviewer prompt (PowerShell)

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/interview/publish_prompt \
  -Method POST -ContentType 'application/json' \
  -Body (ConvertTo-Json @{ room_name='test-room'; prompt='Please implement twoSum in TypeScript'; file='shared_workspace.ts' })
```

Or using curl (bash)

```bash
curl -X POST http://127.0.0.1:8000/api/interview/publish_prompt \
  -H "Content-Type: application/json" \
  -d '{"room_name":"test-room","prompt":"Please implement twoSum in TypeScript","file":"shared_workspace.ts"}'
```

Server-side publisher script (convenience)

```bash
python backend/tools/publish_code_update.py test-room "// sample code update from tool"
```

Where to look for persisted editor state
- The agent persists shared editor snapshots to `backend/data/{room_name}_code.json` when an agent or participant processes `code_update` events.

Quick troubleshooting
- Vite JSX parse errors: check for mismatched tags in `frontend/src/components/InterviewRoom.tsx` (unclosed `<div>`/component).
- LiveKit 401 / invalid token: verify `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` and system clock sync (Windows time service).
- Duplicate worker/agent processes can cause token/auth errors — ensure only the venv worker is running.

Git tips
- I pushed changes to branch `assistant/sync-2026-04-14`. Create a PR to merge into `main` on GitHub.

If you'd like, I can run the browser join and visually confirm the prompt appears in the editor next.
