from collections import defaultdict
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.camera_manager import camera_manager
from backend.event_manager import event_manager
from backend.models import ObservationEvent, TrackSelection


app = FastAPI(
    title="TrackVision AI Backend",
    description="Backend API for multi-camera person tracking",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

active_tracks = {}
track_history = defaultdict(list)
selected_track = None


@app.get("/")
def health_check():
    return {
        "message": "TrackVision AI Backend is running",
        "status": "online",
        "timestamp_utc": datetime.now(timezone.utc).isoformat()
    }


@app.get("/api/cameras")
def get_cameras():
    return {
        "count": len(camera_manager.get_all_cameras()),
        "cameras": camera_manager.get_all_cameras()
    }


@app.get("/api/tracks/active")
def get_active_tracks():
    return {
        "count": len(active_tracks),
        "tracks": list(active_tracks.values())
    }


@app.get("/api/tracks/{global_id}/history")
def get_track_history(global_id: str):
    return {
        "global_track_id": global_id,
        "history": track_history.get(global_id, [])
    }


@app.post("/api/tracks/select")
def select_track(selection: TrackSelection):
    global selected_track

    selected_track = selection.global_track_id

    return {
        "message": "Track selected",
        "global_track_id": selected_track
    }


@app.get("/api/events")
def get_events():
    return {
        "count": len(event_manager.get_recent_events()),
        "events": event_manager.get_recent_events()
    }


@app.post("/api/observations")
async def receive_observation(observation: ObservationEvent):
    camera = camera_manager.get_camera(observation.camera_id)

    if camera is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Unknown camera_id")

    event_data = observation.model_dump(mode="json")

    await event_manager.publish(event_data)

    return {
        "message": "Observation received",
        "camera_id": observation.camera_id,
        "local_track_id": observation.local_track_id,
        "event_type": observation.event_type
    }


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    await event_manager.connect(websocket)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        event_manager.disconnect(websocket)
