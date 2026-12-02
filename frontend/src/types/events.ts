export interface ObservationEvent {
  event_type: "observation";
  camera_id: string;
  timestamp_utc: string;
  local_track_id: number;
  bbox_xyxy: [number, number, number, number];
  detector_confidence: number;
  frame_id: number;
  appearance_embedding?: number[] | null;
}

export interface TrackEvent {
  event_type: string;
  camera_id?: string;
  global_track_id?: string | number;
  local_track_id?: number;
  timestamp_utc?: string;
  [key: string]: unknown;
}

export type TrackingEvent = ObservationEvent | TrackEvent;

export interface Camera {
  camera_id: string;
  name: string;
  location: string;
  status: string;
  input_type: "unconfigured" | "upload" | "rtsp";
  error?: string | null;
}

export interface LocalTrack {
  camera_id: string;
  local_track_id: number;
  global_track_id: string | null;
  bbox_xyxy: [number, number, number, number];
  confidence: number;
  last_seen_at: string;
  first_seen_seconds?: number;
  last_seen_seconds?: number;
  video_time_seconds?: number;
  is_visible?: boolean;
}

export interface GlobalTrack {
  global_track_id: string;
  status: "active" | "completed" | "not currently visible";
  observations: LocalTrack[];
}

export interface VideoTimelineSegment {
  camera_id: string;
  camera_name: string;
  local_track_id: number;
  association_order: number;
  source_start_seconds: number;
  source_end_seconds: number;
  duration_seconds: number;
  timeline_start_seconds: number;
  timeline_end_seconds: number;
}

export interface TrackTimeline {
  global_track_id: string;
  sequence_basis: "global-association-order";
  synchronized: false;
  processing: boolean;
  total_duration_seconds: number;
  segments: VideoTimelineSegment[];
}