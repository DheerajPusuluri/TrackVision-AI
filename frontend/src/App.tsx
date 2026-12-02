
import { useEffect, useState, type FormEvent } from "react";
import "./style.css";

import {
  addLiveCamera,
  associateTrack,
  getActiveTracks,
  getCameraTracks,
  getCameras,
  getEvents,
  identifyTrack,
  selectTrack,
  stopCameraFeed,
  uploadCameraFeed,
} from "./services/api";
import { connectWebSocket } from "./services/websocket";
import { UnifiedTargetPlayer, VideoFeedPlayer } from "./components/Playback";
import type {
  Camera,
  GlobalTrack,
  LocalTrack,
  TrackingEvent,
} from "./types/events";

async function fetchDashboardData() {
  const [cameraData, eventData, trackData] = await Promise.all([
    getCameras(),
    getEvents(),
    getActiveTracks(),
  ]);
  const trackDataByCamera = await Promise.all(
    cameraData.cameras.map(async (camera) => {
      const result = await getCameraTracks(camera.camera_id);
      return [camera.camera_id, result.tracks] as const;
    })
  );
  return {
    cameras: cameraData.cameras,
    events: eventData.events,
    tracks: trackData.tracks,
    cameraTracks: Object.fromEntries(trackDataByCamera),
  };
}

function App() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [events, setEvents] = useState<TrackingEvent[]>([]);
  const [activeTracks, setActiveTracks] = useState<GlobalTrack[]>([]);
  const [cameraTracks, setCameraTracks] = useState<Record<string, LocalTrack[]>>(
    {}
  );
  const [loading, setLoading] = useState(true);
  const [isBackendConnected, setIsBackendConnected] = useState(false);
  const [error, setError] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploadFiles, setUploadFiles] = useState<FileList | null>(null);
  const [uploadCameraId, setUploadCameraId] = useState("");
  const [uploadName, setUploadName] = useState("");
  const [uploadLocation, setUploadLocation] = useState("");
  const [liveCameraId, setLiveCameraId] = useState("");
  const [liveName, setLiveName] = useState("");
  const [liveLocation, setLiveLocation] = useState("");
  const [liveUrl, setLiveUrl] = useState("");
  const [selectedGlobalId, setSelectedGlobalId] = useState("");
  const [viewMode, setViewMode] = useState<"grid" | "focus">("grid");

  useEffect(() => {
    let mounted = true;

    async function loadDashboard() {
      try {
        const data = await fetchDashboardData();

        if (!mounted) return;

        setCameras(data.cameras);
        setEvents(data.events);
        setActiveTracks(data.tracks);
        setCameraTracks(data.cameraTracks);
        setIsBackendConnected(true);
        setError("");
      } catch (err) {
        if (!mounted) return;

        setIsBackendConnected(false);
        setError(
          err instanceof Error ? err.message : "Unable to connect to backend"
        );
      } finally {
        if (mounted) setLoading(false);
      }
    }

    loadDashboard();

    const interval = window.setInterval(loadDashboard, 2000);

    const socket = connectWebSocket((event) => {
      if (!mounted) return;

      setEvents((previous) => [...previous, event].slice(-200));
    });

    return () => {
      mounted = false;
      window.clearInterval(interval);
      socket.close();
    };
  }, []);

  const feedCameras = cameras.filter(
    (camera) => camera.input_type !== "unconfigured"
  );

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const files = Array.from(uploadFiles ?? []);
    if (files.length === 0) {
      setActionError("Choose at least one video file to upload.");
      return;
    }

    setBusy(true);
    setActionError("");
    setActionMessage("");
    try {
      for (const [index, file] of files.entries()) {
        const formData = new FormData();
        formData.append("video", file);
        if (uploadCameraId && index === 0) {
          formData.append("camera_id", uploadCameraId);
        }
        formData.append(
          "name",
          files.length === 1 && uploadName.trim()
            ? uploadName.trim()
            : file.name.replace(/\.[^.]+$/, "")
        );
        formData.append("location", uploadLocation);
        await uploadCameraFeed(formData);
      }
      setActionMessage(
        `${files.length} video feed${files.length === 1 ? "" : "s"} uploaded.`
      );
      setUploadFiles(null);
      form.reset();
      await refreshDashboard();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not upload the video feed."
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleAddLiveCamera(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setActionError("");
    setActionMessage("");
    try {
      await addLiveCamera({
        ...(liveCameraId ? { camera_id: liveCameraId } : {}),
        name: liveName.trim() || "Live camera",
        location: liveLocation.trim(),
        source_url: liveUrl.trim(),
      });
      setActionMessage("Live camera connection requested.");
      setLiveUrl("");
      await refreshDashboard();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not connect the live camera."
      );
    } finally {
      setBusy(false);
    }
  }

  async function refreshDashboard() {
    try {
      const data = await fetchDashboardData();
      setCameras(data.cameras);
      setEvents(data.events);
      setActiveTracks(data.tracks);
      setCameraTracks(data.cameraTracks);
      setIsBackendConnected(true);
      setError("");
    } catch (err) {
      setIsBackendConnected(false);
      setError(err instanceof Error ? err.message : "Unable to connect to backend");
    }
  }

  async function handleIdentifyTrack(cameraId: string, localTrackId: number) {
    setActionError("");
    setActionMessage("");
    try {
      const result = await identifyTrack({
        camera_id: cameraId,
        local_track_id: localTrackId,
      });
      setSelectedGlobalId(result.global_track_id);
      setActionMessage(`Tracking ${result.global_track_id}.`);
      await refreshDashboard();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not select this person."
      );
    }
  }

  async function handleAssociateTrack(cameraId: string, localTrackId: number) {
    if (!selectedGlobalId) return;
    setActionError("");
    setActionMessage("");
    try {
      await associateTrack({
        global_track_id: selectedGlobalId,
        camera_id: cameraId,
        local_track_id: localTrackId,
      });
      setActionMessage(
        `Confirmed this camera track as ${selectedGlobalId}.`
      );
      await refreshDashboard();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not confirm this match."
      );
    }
  }

  async function handleSelectTrack(globalTrackId: string) {
    setSelectedGlobalId(globalTrackId);
    if (!globalTrackId) return;
    setActionError("");
    try {
      await selectTrack(globalTrackId);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not select this target."
      );
    }
  }

  async function handleTrackCheckbox(track: LocalTrack, checked: boolean) {
    if (!checked) {
      if (track.global_track_id === selectedGlobalId) {
        setSelectedGlobalId("");
      }
      return;
    }

    if (track.global_track_id) {
      await handleSelectTrack(track.global_track_id);
    } else {
      await handleIdentifyTrack(track.camera_id, track.local_track_id);
    }
  }

  async function handleStopFeed(cameraId: string) {
    setActionError("");
    setActionMessage("");
    try {
      await stopCameraFeed(cameraId);
      setActionMessage(`Stopped feed ${cameraId}.`);
      await refreshDashboard();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not stop the camera feed."
      );
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon">TV</span>
          <div>
            <h1>TrackVision AI</h1>
            <p>Intelligent Multi-Camera Tracking</p>
          </div>
        </div>

        <div
          className={`system-status${isBackendConnected ? "" : " system-status--offline"}`}
        >
          <span
            className={`status-dot${isBackendConnected ? "" : " status-dot--offline"}`}
          ></span>
          {isBackendConnected ? "BACKEND CONNECTED" : "BACKEND DISCONNECTED"}
        </div>
      </header>

      <main className="dashboard">
        <section className="welcome">
          <div>
            <p className="eyebrow">SURVEILLANCE OVERVIEW</p>
            <h2>Camera Feed &amp; Person Tracking</h2>
            <p>
              Upload camera videos, select a person once, and follow high-confidence
              matches across feeds.
            </p>
          </div>
          <span className="live-label">YOLO + BYTETRACK</span>
        </section>

        {error && (
          <div className="notice notice--error">Backend connection error: {error}</div>
        )}

        <section className="ingest-grid">
          <form className="control-panel" onSubmit={handleUpload}>
            <div className="section-heading">
              <div>
                <h3>Upload video feeds</h3>
                <p>MP4, MOV, AVI, or MKV · up to 512 MB per video</p>
              </div>
            </div>
            <label>
              Video file(s)
              <input
                type="file"
                accept="video/mp4,video/quicktime,video/x-msvideo,video/x-matroska"
                multiple
                onChange={(event) => setUploadFiles(event.currentTarget.files)}
              />
            </label>
            <div className="form-row">
              <label>
                Use camera slot
                <select
                  value={uploadCameraId}
                  onChange={(event) => setUploadCameraId(event.target.value)}
                >
                  <option value="">Create new camera(s)</option>
                  {cameras.map((camera) => (
                    <option key={camera.camera_id} value={camera.camera_id}>
                      {camera.camera_id} — {camera.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Camera name (single file)
                <input
                  value={uploadName}
                  onChange={(event) => setUploadName(event.target.value)}
                  placeholder="Use filename"
                />
              </label>
            </div>
            <label>
              Location
              <input
                value={uploadLocation}
                onChange={(event) => setUploadLocation(event.target.value)}
                placeholder="e.g. Main entrance"
              />
            </label>
            <button type="submit" disabled={busy}>
              {busy ? "Uploading / connecting..." : "Upload and process"}
            </button>
          </form>

          <form className="control-panel" onSubmit={handleAddLiveCamera}>
            <div className="section-heading">
              <div>
                <h3>Connect live camera</h3>
                <p>Provide an RTSP or RTSPS stream URL</p>
              </div>
            </div>
            <label>
              Stream URL
              <input
                type="url"
                required
                value={liveUrl}
                onChange={(event) => setLiveUrl(event.target.value)}
                placeholder="rtsp://camera-address:554/stream"
              />
            </label>
            <div className="form-row">
              <label>
                Use camera slot
                <select
                  value={liveCameraId}
                  onChange={(event) => setLiveCameraId(event.target.value)}
                >
                  <option value="">Create new camera</option>
                  {cameras.map((camera) => (
                    <option key={camera.camera_id} value={camera.camera_id}>
                      {camera.camera_id} — {camera.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Camera name
                <input
                  value={liveName}
                  onChange={(event) => setLiveName(event.target.value)}
                  placeholder="Live camera"
                />
              </label>
            </div>
            <label>
              Location
              <input
                value={liveLocation}
                onChange={(event) => setLiveLocation(event.target.value)}
                placeholder="e.g. Parking area"
              />
            </label>
            <button type="submit" disabled={busy}>
              {busy ? "Uploading / connecting..." : "Connect RTSP feed"}
            </button>
          </form>
        </section>

        {(actionError || actionMessage) && (
          <div className={`notice${actionError ? " notice--error" : ""}`}>
            {actionError || actionMessage}
          </div>
        )}

        <section className="stats">
          <div className="stat-card">
            <span>Camera Feeds</span>
            <strong>
              {loading ? "--" : feedCameras.length}
            </strong>
            <small>Configured and uploaded</small>
          </div>

          <div className="stat-card">
            <span>Tracked Targets</span>
            <strong>
              {loading
                ? "--"
                : activeTracks.filter((track) => track.status === "active").length}
            </strong>
            <small>Selected targets visible now</small>
          </div>

          <div className="stat-card">
            <span>Tracking Events</span>
            <strong>{loading ? "--" : events.length}</strong>
            <small>Backend and camera events</small>
          </div>
        </section>

        <section className="video-panel">
          <div className="section-heading">
            <div>
              <h3>Combined tracking view</h3>
              <p>
                Select a person once. High-confidence appearance matches link
                automatically, and Follow Target shows one feed at a time.
              </p>
            </div>
            <div className="view-switch">
              <button
                type="button"
                className={viewMode === "grid" ? "selected" : ""}
                onClick={() => setViewMode("grid")}
              >
                All feeds
              </button>
              <button
                type="button"
                className={viewMode === "focus" ? "selected" : ""}
                onClick={() => setViewMode("focus")}
              >
                Follow target
              </button>
            </div>
          </div>

          {viewMode === "grid" ? (
            <div className="camera-grid">
              {feedCameras.map((camera) => (
                <CameraCard
                  key={camera.camera_id}
                  camera={camera}
                  tracks={cameraTracks[camera.camera_id] ?? []}
                  selectedGlobalId={selectedGlobalId}
                  onTrackCheckbox={handleTrackCheckbox}
                  onAssociateTrack={handleAssociateTrack}
                  onStop={handleStopFeed}
                />
              ))}
              {feedCameras.length === 0 && (
                <div className="empty-feed-state">
                  No camera feeds yet. Upload a video or connect an RTSP camera.
                </div>
              )}
            </div>
          ) : selectedGlobalId ? (
            <UnifiedTargetPlayer
              key={selectedGlobalId}
              globalTrackId={selectedGlobalId}
            />
          ) : (
            <div className="stream-placeholder">
              Select a person in All Feeds to start a unified timeline.
            </div>
          )}
        </section>

        <section className="events-panel">
          <div className="section-heading">
            <div>
              <h3>Recent tracking events</h3>
              <p>Camera feeds and person-match events</p>
            </div>
          </div>

          {events.length === 0 ? (
            <div className="empty-events">No tracking events yet.</div>
          ) : (
            events.slice().reverse().map((event, index) => (
              <div
                className="event-row"
                key={`${index}-${event.timestamp_utc ?? ""}`}
              >
                <strong>{event.event_type}</strong>
                {" — "}
                {event.camera_id ?? "System"}
                {"local_track_id" in event &&
                event.local_track_id !== undefined
                  ? ` | Local ID: ${event.local_track_id}`
                  : ""}
                {"global_track_id" in event &&
                event.global_track_id !== undefined
                  ? ` | Target: ${event.global_track_id}`
                  : ""}
              </div>
            ))
          )}
        </section>
      </main>
    </div>
  );
}

interface CameraCardProps {
  camera: Camera;
  tracks: LocalTrack[];
  selectedGlobalId: string;
  onTrackCheckbox: (track: LocalTrack, checked: boolean) => void;
  onAssociateTrack: (cameraId: string, localTrackId: number) => void;
  onStop: (cameraId: string) => void;
}

function CameraCard({
  camera,
  tracks,
  selectedGlobalId,
  onTrackCheckbox,
  onAssociateTrack,
  onStop,
}: CameraCardProps) {
  const hasFeed = camera.input_type !== "unconfigured";

  return (
    <article className="camera-card">
      <div className="camera-info">
        <div>
          <strong>{camera.camera_id} · {camera.name}</strong>
          <span className={`camera-status camera-status--${camera.status}`}>
            {camera.status.toUpperCase()}
          </span>
          <small>
            {camera.location} · {camera.input_type === "unconfigured" ? "No source" : camera.input_type}
          </small>
        </div>
        {hasFeed && (
          <button
            className="secondary-button"
            type="button"
            onClick={() => onStop(camera.camera_id)}
          >
            Stop
          </button>
        )}
      </div>

      <VideoFeedPlayer
        cameraId={camera.camera_id}
        cameraName={camera.name}
        inputType={camera.input_type}
        selectedGlobalId={selectedGlobalId}
      />

      {tracks.length > 0 && (
        <div className="track-candidates">
          <strong>Detected people — select the same Global Track ID</strong>
          {tracks.map((track) => (
            <div className="track-candidate" key={track.local_track_id}>
              <label className="track-checkbox">
                <input
                  type="checkbox"
                  checked={
                    Boolean(selectedGlobalId) &&
                    track.global_track_id === selectedGlobalId
                  }
                  aria-label={
                    track.global_track_id
                      ? `Select ${track.global_track_id} in ${camera.camera_id}`
                      : `Start target from local person ${track.local_track_id} in ${camera.camera_id}`
                  }
                  onChange={(event) =>
                    onTrackCheckbox(track, event.currentTarget.checked)
                  }
                />
                <span>
                  Person · Local ID {track.local_track_id}
                  {track.global_track_id ? ` · ${track.global_track_id}` : ""}
                </span>
                <small>
                  {track.global_track_id
                    ? `Linked to ${track.global_track_id}`
                    : track.last_seen_seconds !== undefined
                      ? `Unmatched · last seen at ${track.last_seen_seconds.toFixed(1)}s`
                      : "Unmatched person"}
                </small>
              </label>
              {selectedGlobalId && !track.global_track_id && (
                <button
                  className="track-link-button"
                  type="button"
                  onClick={() =>
                    onAssociateTrack(camera.camera_id, track.local_track_id)
                  }
                >
                  Confirm as {selectedGlobalId}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {camera.status === "error" && camera.error && (
        <div className="camera-error">{camera.error}</div>
      )}
    </article>
  );
}

export default App;
