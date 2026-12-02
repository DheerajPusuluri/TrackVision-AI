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
If the backend is running on a different URL, set `VITE_API_URL` in the frontend environment (for example, `http://127.0.0.1:8001`).

## Add camera feeds

The dashboard can process uploaded recordings and live RTSP/RTSPS cameras:

- In **Upload video feeds**, choose one or more MP4, MOV, AVI, or MKV files (maximum 512 MB each). Each uploaded video becomes a camera feed and is processed by the backend for person detections and tracks.
- In **Connect live camera**, enter an `rtsp://` or `rtsps://` URL. The backend reads and processes frames while the stream is available.
- Choose an existing camera slot to replace its placeholder, or leave the slot set to **Create new camera**.
- **All feeds** shows only cameras with an uploaded or connected source; the unused camera placeholders are hidden.
- Check a detected person to start tracking them. The selection is keyed by Global Track ID, so confirmed matches are highlighted across feeds. The backend automatically links only high-confidence appearance matches; ambiguous matches remain unlinked and can be explicitly confirmed by the user.
- **All feeds** uses independent HTML video players for uploaded recordings, with play/pause, click-to-toggle, seeking, time display, fullscreen, and video-relative detection overlays. RTSP feeds remain live previews and do not have a seekable timeline.
- **Follow target** shows one uploaded video player and one combined progress bar containing only recorded intervals where the selected target was observed. It moves to the next matched video segment automatically and keeps the selected Global Track ID. Segments use video-relative positions and association order; independently recorded videos are not time-synchronized. Live RTSP feeds do not have a combined prerecorded timeline.
- Automatic matching uses upper/lower clothing-color histograms as a conservative visual heuristic, not face recognition or guaranteed identity verification. Similar outfits can cause false matches; review the video before relying on an automatic link.

Uploaded files are stored under `backend/uploads/`, which is excluded from Git. Feed registrations, associations, and sampled tracking history are kept in backend memory and must be added again after restarting the backend. Uploaded videos are served with byte-range support for browser seeking; RTSP previews use MJPEG.

The backend requirements include Ultralytics and its tracking dependency. Install or update them with:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```
