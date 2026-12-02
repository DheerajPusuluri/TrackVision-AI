import mimetypes
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse

from backend.camera_manager import camera_manager
from backend.camera_feed_manager import camera_feed_manager
from backend.event_manager import event_manager
from backend.models import (
    LiveCameraRequest,
    LocalTrackSelection,
    ObservationEvent,
    TrackAssociation,
    TrackSelection,
)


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

track_history = defaultdict(list)
UPLOADS_DIR = Path(__file__).resolve().parent / "uploads"
MAX_UPLOAD_SIZE = 512 * 1024 * 1024
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv"}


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


@app.post("/api/cameras/upload", status_code=201)
async def upload_camera_feed(
    video: UploadFile = File(...),
    camera_id: str | None = Form(default=None),
    name: str | None = Form(default=None),
    location: str = Form(default=""),
):
    extension = Path(video.filename or "").suffix.lower()
    if extension not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Upload an MP4, MOV, AVI, or MKV video",
        )
    if camera_id and camera_manager.get_camera(camera_id) is None:
        raise HTTPException(status_code=404, detail="Unknown camera_id")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    saved_path = UPLOADS_DIR / f"{uuid4().hex}{extension}"
    total_bytes = 0
    upload_complete = False
    try:
        with saved_path.open("wb") as destination:
            while chunk := await video.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Video upload exceeds the 512 MB limit",
                    )
                destination.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="The uploaded video is empty")
        upload_complete = True
    finally:
        await video.close()
        if not upload_complete:
            saved_path.unlink(missing_ok=True)

    camera_name = (name or "").strip() or Path(video.filename or "Camera").stem
    try:
        camera = camera_manager.create_or_update(
            camera_id,
            camera_name,
            location.strip() or camera_name,
            "upload",
        )
    except KeyError as error:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=404, detail=str(error)) from error

    feed = camera_feed_manager.add_feed(camera.camera_id, saved_path, "upload")
    await event_manager.publish(
        {
            "event_type": "camera_feed_added",
            "camera_id": camera.camera_id,
            "input_type": "upload",
            "status": feed.status(),
        }
    )
    return {
        "camera": camera_manager.get_camera(camera.camera_id),
        "message": "Video uploaded; person detection is starting",
    }


@app.post("/api/cameras/live", status_code=201)
async def add_live_camera(request: LiveCameraRequest):
    try:
        parsed_url = urlparse(request.source_url)
        hostname = parsed_url.hostname
        parsed_url.port
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail="Live camera source must be a valid rtsp:// or rtsps:// URL",
        ) from error
    if parsed_url.scheme not in {"rtsp", "rtsps"} or not hostname:
        raise HTTPException(
            status_code=422,
            detail="Live camera source must be a valid rtsp:// or rtsps:// URL",
        )
    if request.camera_id and camera_manager.get_camera(request.camera_id) is None:
        raise HTTPException(status_code=404, detail="Unknown camera_id")

    try:
        camera = camera_manager.create_or_update(
            request.camera_id,
            request.name.strip() or "Live camera",
            request.location.strip() or request.name.strip() or "Live camera",
            "rtsp",
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    feed = camera_feed_manager.add_feed(
        camera.camera_id,
        request.source_url,
        "rtsp",
    )
    await event_manager.publish(
        {
            "event_type": "camera_feed_added",
            "camera_id": camera.camera_id,
            "input_type": "rtsp",
            "status": feed.status(),
        }
    )
    return {
        "camera": camera_manager.get_camera(camera.camera_id),
        "message": "Live camera connection is starting",
    }


@app.delete("/api/cameras/{camera_id}/feed")
async def stop_camera_feed(camera_id: str):
    if camera_manager.get_camera(camera_id) is None:
        raise HTTPException(status_code=404, detail="Unknown camera_id")
    if not camera_feed_manager.remove_feed(camera_id):
        raise HTTPException(status_code=404, detail="Camera has no active feed")
    await event_manager.publish(
        {"event_type": "camera_feed_stopped", "camera_id": camera_id}
    )
    return {"message": "Camera feed stopped", "camera_id": camera_id}


@app.get("/api/cameras/{camera_id}/stream")
def get_camera_stream(camera_id: str):
    feed = camera_feed_manager.get_feed(camera_id)
    if feed is None:
        raise HTTPException(status_code=404, detail="Camera has no active feed")

    def frames():
        last_sequence = -1
        while True:
            jpeg, sequence, status = feed.frame_state()
            if jpeg is not None and sequence != last_sequence:
                last_sequence = sequence
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + jpeg
                    + b"\r\n"
                )
            if status in {"completed", "error", "offline"}:
                return
            time.sleep(0.05)

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/cameras/{camera_id}/video")
def get_uploaded_video(camera_id: str, request: Request):
    if camera_manager.get_camera(camera_id) is None:
        raise HTTPException(status_code=404, detail="Unknown camera_id")
    video_path = camera_feed_manager.video_path(camera_id)
    if video_path is None:
        raise HTTPException(
            status_code=404,
            detail="This camera does not have an uploaded video",
        )

    file_size = video_path.stat().st_size
    media_type = mimetypes.guess_type(video_path.name)[0] or "application/octet-stream"
    range_header = request.headers.get("range")
    if range_header is None:
        return FileResponse(
            video_path,
            media_type=media_type,
            headers={"Accept-Ranges": "bytes"},
        )

    unit, separator, byte_range = range_header.partition("=")
    if unit != "bytes" or not separator or "," in byte_range:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    first, separator, last = byte_range.partition("-")
    try:
        if not separator:
            raise ValueError("Invalid byte range")
        if first:
            start = int(first)
            end = int(last) if last else file_size - 1
        else:
            suffix_length = int(last)
            if suffix_length <= 0:
                raise ValueError("Invalid suffix range")
            start = max(file_size - suffix_length, 0)
            end = file_size - 1
    except ValueError:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    if start < 0 or start >= file_size or end < start:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    end = min(end, file_size - 1)
    content_length = end - start + 1

    def file_chunks():
        with video_path.open("rb") as source:
            source.seek(start)
            remaining = content_length
            while remaining:
                chunk = source.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        file_chunks(),
        status_code=206,
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(content_length),
            "Content-Range": f"bytes {start}-{end}/{file_size}",
        },
    )


@app.get("/api/cameras/{camera_id}/tracks")
def get_camera_tracks(camera_id: str):
    if camera_manager.get_camera(camera_id) is None:
        raise HTTPException(status_code=404, detail="Unknown camera_id")
    return {
        "camera_id": camera_id,
        "tracks": camera_feed_manager.get_camera_tracks(camera_id),
    }


@app.get("/api/cameras/{camera_id}/observations")
def get_video_observations(
    camera_id: str,
    time_seconds: float = Query(ge=0),
):
    if camera_manager.get_camera(camera_id) is None:
        raise HTTPException(status_code=404, detail="Unknown camera_id")
    metadata = camera_feed_manager.video_metadata(camera_id)
    if metadata is None:
        raise HTTPException(
            status_code=404,
            detail="This camera does not have an uploaded video",
        )
    tracks = camera_feed_manager.tracks_at(camera_id, time_seconds)
    return {
        "camera_id": camera_id,
        "time_seconds": time_seconds,
        "tracks": tracks,
    }


@app.get("/api/tracks/active")
def get_active_tracks():
    tracks = camera_feed_manager.active_tracks()
    return {
        "count": sum(track["status"] == "active" for track in tracks),
        "tracks": tracks,
    }


@app.get("/api/tracks/{global_id}/history")
def get_track_history(global_id: str):
    return {
        "global_track_id": global_id,
        "history": track_history.get(global_id, [])
    }


@app.get("/api/tracks/{global_id}/timeline")
def get_track_timeline(global_id: str):
    try:
        return camera_feed_manager.track_timeline(global_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/tracks/select")
def select_track(selection: TrackSelection):
    try:
        camera_feed_manager.select_identity(selection.global_track_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    return {
        "message": "Track selected",
        "global_track_id": selection.global_track_id,
    }


@app.post("/api/tracks/identify", status_code=201)
async def identify_track(selection: LocalTrackSelection):
    try:
        identity = camera_feed_manager.create_identity(
            selection.camera_id,
            selection.local_track_id,
        )
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    await event_manager.publish(
        {
            "event_type": "track_identified",
            **identity,
            "local_track_id": selection.local_track_id,
        }
    )
    return identity


@app.post("/api/tracks/associate")
async def associate_track(association: TrackAssociation):
    try:
        result = camera_feed_manager.associate(
            association.global_track_id,
            association.camera_id,
            association.local_track_id,
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    await event_manager.publish({"event_type": "track_associated", **result})
    return result


@app.get("/api/tracks/selected-camera")
def get_selected_track_camera():
    return {"camera_id": camera_feed_manager.selected_camera()}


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
