# TrackVision-AI
TrackVision AI is an intelligent multi-camera monitoring prototype that uses YOLO for person detection, ByteTrack for tracking, and AI-assisted camera handoff to follow selected individuals across camera feeds through a real-time dashboard.

## Run locally

Start the backend from the repository root in one PowerShell terminal:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

If the backend virtual environment has not been created yet:

```powershell
py -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Start the frontend from the `frontend` directory in a second terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open the local URL printed by Vite (normally http://localhost:5173). The backend health endpoint is http://127.0.0.1:8000/.
Camera entries in `config/cameras.json` are placeholders until their video sources are configured.
