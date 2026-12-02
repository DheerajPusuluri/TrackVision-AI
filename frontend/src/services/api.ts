import type {
  Camera,
  GlobalTrack,
  LocalTrack,
  TrackingEvent,
  TrackTimeline,
} from "../types/events";
import { API_URL } from "./config";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // Keep the HTTP status when the response is not JSON.
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export function getCameras() {
  return request<{ cameras: Camera[] }>("/api/cameras");
}

export function getActiveTracks() {
  return request<{ tracks: GlobalTrack[] }>("/api/tracks/active");
}

export function getEvents() {
  return request<{ events: TrackingEvent[] }>("/api/events");
}

export function sendObservation(observation: unknown) {
  return request<{ message: string; camera_id: string; local_track_id: number }>(
    "/api/observations",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(observation),
    }
  );
}

export function getCameraTracks(cameraId: string) {
  return request<{ tracks: LocalTrack[] }>(
    `/api/cameras/${encodeURIComponent(cameraId)}/tracks`
  );
}

export function getCameraObservations(cameraId: string, timeSeconds: number) {
  const query = new URLSearchParams({ time_seconds: String(timeSeconds) });
  return request<{ camera_id: string; tracks: LocalTrack[] }>(
    `/api/cameras/${encodeURIComponent(cameraId)}/observations?${query}`
  );
}

export function getTrackTimeline(globalTrackId: string) {
  return request<TrackTimeline>(
    `/api/tracks/${encodeURIComponent(globalTrackId)}/timeline`
  );
}

export function uploadCameraFeed(formData: FormData) {
  return request<{ camera: Camera; message: string }>("/api/cameras/upload", {
    method: "POST",
    body: formData,
  });
}

export function addLiveCamera(input: {
  camera_id?: string;
  name: string;
  location: string;
  source_url: string;
}) {
  return request<{ camera: Camera; message: string }>("/api/cameras/live", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

export function identifyTrack(input: {
  camera_id: string;
  local_track_id: number;
}) {
  return request<{ global_track_id: string }>("/api/tracks/identify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

export function associateTrack(input: {
  global_track_id: string;
  camera_id: string;
  local_track_id: number;
}) {
  return request<{ global_track_id: string }>("/api/tracks/associate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

export function selectTrack(global_track_id: string) {
  return request<{ global_track_id: string }>("/api/tracks/select", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ global_track_id }),
  });
}

export function stopCameraFeed(cameraId: string) {
  return request<{ message: string }>(
    `/api/cameras/${encodeURIComponent(cameraId)}/feed`,
    { method: "DELETE" }
  );
}

export function cameraStreamUrl(cameraId: string) {
  return `${API_URL}/api/cameras/${encodeURIComponent(cameraId)}/stream`;
}

export function cameraVideoUrl(cameraId: string) {
  return `${API_URL}/api/cameras/${encodeURIComponent(cameraId)}/video`;
}