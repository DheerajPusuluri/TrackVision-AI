import { useEffect, useRef, useState } from "react";

import {
  cameraStreamUrl,
  cameraVideoUrl,
  getCameraObservations,
  getTrackTimeline,
} from "../services/api";
import type { LocalTrack, TrackTimeline, VideoTimelineSegment } from "../types/events";

interface VideoFeedPlayerProps {
  cameraId: string;
  cameraName: string;
  inputType: "unconfigured" | "upload" | "rtsp";
  selectedGlobalId: string;
}

interface VideoTrackOverlayProps {
  width: number;
  height: number;
  tracks: LocalTrack[];
  selectedGlobalId: string;
}

function VideoTrackOverlay({
  width,
  height,
  tracks,
  selectedGlobalId,
}: VideoTrackOverlayProps) {
  if (width <= 0 || height <= 0 || tracks.length === 0) return null;

  return (
    <svg
      className="video-track-overlay"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
    >
      {tracks.map((track) => {
        const [x1, y1, x2, y2] = track.bbox_xyxy;
        const selected =
          Boolean(selectedGlobalId) &&
          track.global_track_id === selectedGlobalId;
        const label = track.global_track_id ?? `Local ${track.local_track_id}`;
        return (
          <g key={`${track.camera_id}-${track.local_track_id}`}>
            <rect
              x={x1}
              y={y1}
              width={Math.max(0, x2 - x1)}
              height={Math.max(0, y2 - y1)}
              className={
                selected ? "video-track-box video-track-box--selected" : "video-track-box"
              }
            />
            <text
              x={x1}
              y={Math.max(20, y1 - 6)}
              className="video-track-label"
            >
              {label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function formatPlaybackTime(value: number) {
  const totalSeconds = Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0;
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const clock = `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  return hours > 0 ? `${String(hours).padStart(2, "0")}:${clock}` : clock;
}

function useFullscreen(playerRef: React.RefObject<HTMLDivElement | null>) {
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    function updateFullscreenState() {
      setIsFullscreen(document.fullscreenElement === playerRef.current);
    }

    document.addEventListener("fullscreenchange", updateFullscreenState);
    return () =>
      document.removeEventListener("fullscreenchange", updateFullscreenState);
  }, [playerRef]);

  async function toggleFullscreen() {
    const player = playerRef.current;
    if (!player) return;

    setError("");
    try {
      if (document.fullscreenElement === player) {
        await document.exitFullscreen();
      } else {
        await player.requestFullscreen();
      }
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not change fullscreen mode."
      );
    }
  }

  return { isFullscreen, error, toggleFullscreen };
}

export function VideoFeedPlayer({
  cameraId,
  cameraName,
  inputType,
  selectedGlobalId,
}: VideoFeedPlayerProps) {
  const playerRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const lastObservationBucket = useRef(-1);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [videoSize, setVideoSize] = useState({ width: 0, height: 0 });
  const [observations, setObservations] = useState<LocalTrack[]>([]);
  const [trackingError, setTrackingError] = useState("");
  const { isFullscreen, error: fullscreenError, toggleFullscreen } =
    useFullscreen(playerRef);

  async function refreshObservations(timeSeconds: number, force = false) {
    const bucket = Math.floor(timeSeconds * 5);
    if (!force && bucket === lastObservationBucket.current) return;
    lastObservationBucket.current = bucket;
    try {
      const result = await getCameraObservations(cameraId, timeSeconds);
      setObservations(result.tracks);
      setTrackingError("");
    } catch (reason) {
      setTrackingError(
        reason instanceof Error ? reason.message : "Could not load tracking boxes."
      );
    }
  }

  async function togglePlayback() {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      try {
        await video.play();
        setIsPlaying(true);
      } catch (reason) {
        setTrackingError(
          reason instanceof Error ? reason.message : "Could not play this video."
        );
      }
    } else {
      video.pause();
      setIsPlaying(false);
    }
  }

  if (inputType !== "upload") {
    return (
      <div className="video-player video-player--live" ref={playerRef}>
        <div className="video-viewport">
          <img
            className="camera-stream"
            src={cameraStreamUrl(cameraId)}
            alt={`Live ${cameraName} feed`}
          />
        </div>
        <div className="playback-controls">
          <span>LIVE · seeking is available for uploaded videos</span>
          <button
            className="secondary-button"
            type="button"
            onClick={toggleFullscreen}
          >
            {isFullscreen ? "Exit full screen" : "Full screen"}
          </button>
        </div>
        {fullscreenError && (
          <div className="playback-error">{fullscreenError}</div>
        )}
      </div>
    );
  }

  const seek = (timeSeconds: number) => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(video.duration)) return;
    const nextTime = Math.min(Math.max(0, timeSeconds), video.duration);
    video.currentTime = nextTime;
    setCurrentTime(nextTime);
  };

  return (
    <div className="video-player" ref={playerRef}>
      <div className="video-viewport">
        <video
          ref={videoRef}
          className="camera-video"
          src={cameraVideoUrl(cameraId)}
          preload="metadata"
          playsInline
          onClick={() => void togglePlayback()}
          onLoadedMetadata={(event) => {
            const video = event.currentTarget;
            setDuration(Number.isFinite(video.duration) ? video.duration : 0);
            setVideoSize({ width: video.videoWidth, height: video.videoHeight });
            setCurrentTime(video.currentTime);
            void refreshObservations(video.currentTime, true);
          }}
          onTimeUpdate={(event) => {
            const timeSeconds = event.currentTarget.currentTime;
            setCurrentTime(timeSeconds);
            void refreshObservations(timeSeconds);
          }}
          onPlay={() => setIsPlaying(true)}
          onPause={() => setIsPlaying(false)}
          onSeeked={(event) => {
            void refreshObservations(event.currentTarget.currentTime, true);
          }}
          onError={() => setTrackingError(`Could not load ${cameraName}.`)}
        />
        <VideoTrackOverlay
          width={videoSize.width}
          height={videoSize.height}
          tracks={observations}
          selectedGlobalId={selectedGlobalId}
        />
      </div>
      <div className="playback-controls">
        <button
          className="secondary-button"
          type="button"
          aria-label={`${isPlaying ? "Pause" : "Play"} ${cameraName}`}
          onClick={() => void togglePlayback()}
        >
          {isPlaying ? "Pause" : "Play"}
        </button>
        <input
          className="playback-seek"
          type="range"
          aria-label={`Seek ${cameraName}`}
          min={0}
          max={duration || 0}
          step={0.05}
          value={Math.min(currentTime, duration || 0)}
          disabled={duration <= 0}
          onChange={(event) => seek(Number(event.currentTarget.value))}
        />
        <span className="playback-time">
          {formatPlaybackTime(currentTime)} / {formatPlaybackTime(duration)}
        </span>
        <button
          className="secondary-button"
          type="button"
          onClick={toggleFullscreen}
        >
          {isFullscreen ? "Exit full screen" : "Full screen"}
        </button>
      </div>
      {trackingError && <div className="playback-error">{trackingError}</div>}
      {fullscreenError && <div className="playback-error">{fullscreenError}</div>}
    </div>
  );
}

interface UnifiedTargetPlayerProps {
  globalTrackId: string;
}

export function UnifiedTargetPlayer({
  globalTrackId,
}: UnifiedTargetPlayerProps) {
  const playerRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const pendingSourceTime = useRef<number | null>(null);
  const shouldContinuePlaying = useRef(false);
  const lastObservationBucket = useRef(-1);
  const [timeline, setTimeline] = useState<TrackTimeline | null>(null);
  const [segmentIndex, setSegmentIndex] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [videoSize, setVideoSize] = useState({ width: 0, height: 0 });
  const [observations, setObservations] = useState<LocalTrack[]>([]);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const { isFullscreen, error: fullscreenError, toggleFullscreen } =
    useFullscreen(playerRef);
  const segments = timeline?.segments ?? [];
  const segment = segments[segmentIndex];

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setTimeline(null);
    setSegmentIndex(0);
    setCurrentTime(0);
    setIsPlaying(false);
    shouldContinuePlaying.current = false;

    let refreshTimer: number | undefined;
    async function loadTimeline() {
      try {
        const result = await getTrackTimeline(globalTrackId);
        if (!active) return;
        setTimeline(result);
        setSegmentIndex((current) =>
          Math.min(current, Math.max(0, result.segments.length - 1))
        );
        setError(
          result.segments.length === 0 && !result.processing
            ? "No recorded video segments are available for this target."
            : ""
        );
        if (result.processing) {
          refreshTimer = window.setTimeout(() => void loadTimeline(), 2000);
        }
      } catch (reason) {
        if (active) {
          setError(
            reason instanceof Error ? reason.message : "Could not load the target timeline."
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadTimeline();

    return () => {
      active = false;
      if (refreshTimer !== undefined) window.clearTimeout(refreshTimer);
    };
  }, [globalTrackId]);

  async function refreshObservations(cameraId: string, timeSeconds: number) {
    const bucket = Math.floor(timeSeconds * 5);
    if (bucket === lastObservationBucket.current) return;
    lastObservationBucket.current = bucket;
    try {
      const result = await getCameraObservations(cameraId, timeSeconds);
      setObservations(result.tracks);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not load tracking boxes."
      );
    }
  }

  function transitionTo(index: number, sourceTime: number) {
    const nextSegment = segments[index];
    if (!nextSegment) return;
    pendingSourceTime.current = sourceTime;
    setSegmentIndex(index);
    setCurrentTime(
      nextSegment.timeline_start_seconds +
        sourceTime -
        nextSegment.source_start_seconds
    );
    setObservations([]);
    lastObservationBucket.current = -1;
    setIsTransitioning(true);
  }

  async function togglePlayback() {
    const video = videoRef.current;
    if (!video || !segment) return;
    if (video.paused) {
      shouldContinuePlaying.current = true;
      try {
        await video.play();
        setIsPlaying(true);
      } catch (reason) {
        shouldContinuePlaying.current = false;
        setError(
          reason instanceof Error ? reason.message : "Could not play the target video."
        );
      }
    } else {
      shouldContinuePlaying.current = false;
      video.pause();
      setIsPlaying(false);
    }
  }

  function seekCombinedTimeline(targetTime: number) {
    if (!timeline || segments.length === 0) return;
    const boundedTime = Math.min(
      Math.max(0, targetTime),
      timeline.total_duration_seconds
    );
    const nextIndex =
      boundedTime >= timeline.total_duration_seconds
        ? segments.length - 1
        : Math.max(
            0,
            segments.findIndex(
              (item) => boundedTime < item.timeline_end_seconds
            )
          );
    const nextSegment = segments[nextIndex] ?? segments[segments.length - 1];
    const sourceTime = Math.min(
      nextSegment.source_end_seconds,
      nextSegment.source_start_seconds +
        Math.max(0, boundedTime - nextSegment.timeline_start_seconds)
    );
    setCurrentTime(boundedTime);
    if (nextIndex !== segmentIndex) {
      transitionTo(nextIndex, sourceTime);
      return;
    }
    const video = videoRef.current;
    if (video) {
      video.currentTime = sourceTime;
      void refreshObservations(nextSegment.camera_id, sourceTime);
    }
  }

  function handleTimeUpdate() {
    const video = videoRef.current;
    if (!video || !segment || !timeline) return;
    const sourceTime = video.currentTime;
    const atSegmentEnd =
      sourceTime >= segment.source_end_seconds - 0.04;
    if (atSegmentEnd && segmentIndex < segments.length - 1) {
      const nextSegment = segments[segmentIndex + 1];
      setIsTransitioning(true);
      transitionTo(segmentIndex + 1, nextSegment.source_start_seconds);
      return;
    }
    if (atSegmentEnd && segmentIndex === segments.length - 1) {
      setCurrentTime(timeline.total_duration_seconds);
      shouldContinuePlaying.current = false;
      video.pause();
      setIsPlaying(false);
      return;
    }

    setCurrentTime(
      segment.timeline_start_seconds +
        Math.max(0, sourceTime - segment.source_start_seconds)
    );
    void refreshObservations(segment.camera_id, sourceTime);
  }

  function handleLoadedMetadata() {
    const video = videoRef.current;
    if (!video || !segment) return;
    const sourceTime =
      pendingSourceTime.current ?? segment.source_start_seconds;
    pendingSourceTime.current = null;
    video.currentTime = Math.min(sourceTime, segment.source_end_seconds);
    setVideoSize({ width: video.videoWidth, height: video.videoHeight });
    void refreshObservations(segment.camera_id, video.currentTime);
    setIsTransitioning(false);
    if (shouldContinuePlaying.current) {
      void video.play().then(
        () => setIsPlaying(true),
        (reason: unknown) => {
          shouldContinuePlaying.current = false;
          setIsPlaying(false);
          setError(
            reason instanceof Error ? reason.message : "Could not continue playback."
          );
        }
      );
    }
  }

  if (loading) {
    return <div className="stream-placeholder">Preparing the target timeline…</div>;
  }

  if (!timeline || segments.length === 0) {
    return (
      <div className="stream-placeholder">
        {error ||
          (timeline?.processing
            ? "Video analysis is running; target segments will appear as they are found."
            : "No recorded video segments are available for this target.")}
      </div>
    );
  }

  return (
    <div className="unified-player" ref={playerRef}>
      <div className="unified-player-heading">
        <div>
          <strong>Target {globalTrackId}</strong>
          {segment && (
            <span>
              {segment.camera_name} · {segment.camera_id}
            </span>
          )}
        </div>
        {isTransitioning && segment && (
          <span className="transition-indicator">
            Switching to {segment.camera_name}
          </span>
        )}
      </div>
      {segment && (
        <div className="video-viewport">
          <video
            key={`${segment.camera_id}-${segment.local_track_id}-${segment.source_start_seconds}`}
            ref={videoRef}
            className="camera-video"
            src={cameraVideoUrl(segment.camera_id)}
            preload="auto"
            playsInline
            onClick={() => void togglePlayback()}
            onLoadedMetadata={handleLoadedMetadata}
            onTimeUpdate={handleTimeUpdate}
            onEnded={handleTimeUpdate}
            onError={() =>
              setError(`Could not load video from ${segment.camera_name}.`)
            }
          />
          <VideoTrackOverlay
            width={videoSize.width}
            height={videoSize.height}
            tracks={observations}
            selectedGlobalId={globalTrackId}
          />
        </div>
      )}
      <div className="playback-controls playback-controls--unified">
        <button
          className="secondary-button"
          type="button"
          aria-label={isPlaying ? "Pause target video" : "Play target video"}
          onClick={() => void togglePlayback()}
        >
          {isPlaying ? "Pause" : "Play"}
        </button>
        <input
          className="playback-seek"
          type="range"
          aria-label="Seek combined target timeline"
          min={0}
          max={timeline.total_duration_seconds}
          step={0.05}
          value={Math.min(currentTime, timeline.total_duration_seconds)}
          disabled={timeline.total_duration_seconds <= 0}
          onChange={(event) =>
            seekCombinedTimeline(Number(event.currentTarget.value))
          }
        />
        <span className="playback-time">
          {formatPlaybackTime(currentTime)} /{" "}
          {formatPlaybackTime(timeline.total_duration_seconds)}
        </span>
        <button
          className="secondary-button"
          type="button"
          onClick={toggleFullscreen}
        >
          {isFullscreen ? "Exit full screen" : "Full screen"}
        </button>
      </div>
      <p className="timeline-note">
        Segments follow the order in which Global Track ID links were established.
        Video-relative positions are used; recordings are not time-synchronized.
      </p>
      {(error || fullscreenError) && (
        <div className="playback-error">{error || fullscreenError}</div>
      )}
    </div>
  );
}
