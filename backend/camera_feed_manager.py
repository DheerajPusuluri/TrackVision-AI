import logging
import math
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from ai_engine.local_tracker import LocalTracker
from backend.camera_manager import CameraManager, camera_manager


logger = logging.getLogger(__name__)


class CameraFeed:
    history_sample_interval = 0.2

    def __init__(
        self,
        camera_id: str,
        source: str | Path,
        input_type: Literal["upload", "rtsp"],
        owner: "CameraFeedManager",
        feed_order: int,
    ):
        self.camera_id = camera_id
        self.source = source
        self.input_type = input_type
        self.owner = owner
        self.feed_order = feed_order
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._jpeg: bytes | None = None
        self._sequence = 0
        self._status = "starting"
        self._tracks: list[dict] = []
        self._track_catalog: dict[int, dict] = {}
        self._history: list[dict] = []
        self._video_metadata: dict[str, float | int] = {}
        self._raw_frame = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"camera-feed-{camera_id}",
            daemon=True,
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)

    def status(self) -> str:
        with self._lock:
            return self._status

    def frame_state(self) -> tuple[bytes | None, int, str]:
        with self._lock:
            return self._jpeg, self._sequence, self._status

    def tracks(self) -> list[dict]:
        with self._lock:
            return [dict(track) for track in self._tracks]

    def track_catalog(self) -> list[dict]:
        with self._lock:
            current_ids = {track["local_track_id"] for track in self._tracks}
            catalog = []
            for local_track_id, track in self._track_catalog.items():
                public_track = dict(track)
                public_track["is_visible"] = local_track_id in current_ids
                catalog.append(public_track)
            return catalog

    def history(self) -> list[dict]:
        with self._lock:
            return [
                {
                    "time_seconds": sample["time_seconds"],
                    "tracks": [dict(track) for track in sample["tracks"]],
                }
                for sample in self._history
            ]

    def video_metadata(self) -> dict[str, float | int]:
        with self._lock:
            return dict(self._video_metadata)

    def update_video_duration(self, duration_seconds: float) -> None:
        with self._lock:
            if self._video_metadata:
                self._video_metadata["duration_seconds"] = duration_seconds

    def video_path(self) -> Path | None:
        if self.input_type != "upload":
            return None
        path = Path(self.source)
        return path if path.is_file() else None

    def tracks_at(self, time_seconds: float) -> list[dict]:
        with self._lock:
            if not self._history:
                return []
            sample = min(
                self._history,
                key=lambda item: abs(item["time_seconds"] - time_seconds),
            )
            if (
                abs(sample["time_seconds"] - time_seconds)
                > self.history_sample_interval * 1.1
            ):
                return []
            return [dict(track) for track in sample["tracks"]]

    def segments_for_track(self, local_track_id: int) -> list[tuple[float, float]]:
        with self._lock:
            observed_times = [
                sample["time_seconds"]
                for sample in self._history
                if any(
                    track["local_track_id"] == local_track_id
                    for track in sample["tracks"]
                )
            ]
            metadata = dict(self._video_metadata)
        if not observed_times:
            return []

        fps = float(metadata.get("fps", 25.0))
        video_duration = float(metadata.get("duration_seconds", 0.0))
        frame_duration = 1 / fps if fps > 0 else 1 / 25
        max_gap = self.history_sample_interval * 1.6
        observed_times.sort()
        segments: list[tuple[float, float]] = []
        start = previous = observed_times[0]
        for observed_time in observed_times[1:]:
            if observed_time - previous > max_gap:
                end = min(previous + frame_duration, video_duration)
                segments.append((start, max(start, end)))
                start = observed_time
            previous = observed_time
        end = min(previous + frame_duration, video_duration)
        segments.append((start, max(start, end)))
        return segments

    def _set_status(self, status: str, error: str | None = None) -> None:
        with self._lock:
            self._status = status
        self.owner._update_feed_status(self, status, error)

    def _publish_frame(
        self,
        frame,
        tracks: list[dict],
        time_seconds: float,
        sample_history: bool,
        perform_auto_association: bool = True,
    ) -> None:
        if perform_auto_association:
            self.owner.auto_associate(self.camera_id, tracks)
        annotated = frame.copy()
        for track in tracks:
            track["global_track_id"] = self.owner.global_id_for(
                self.camera_id,
                track["local_track_id"],
            )
            self._draw_track(
                annotated,
                track["local_track_id"],
                track["bbox_xyxy"],
                track["global_track_id"],
            )
        encoded, jpeg = cv2.imencode(
            ".jpg",
            annotated,
            [int(cv2.IMWRITE_JPEG_QUALITY), 80],
        )
        if not encoded:
            raise RuntimeError("Could not encode the processed camera frame")
        with self._lock:
            self._raw_frame = frame.copy()
            self._jpeg = jpeg.tobytes()
            self._tracks = tracks
            for track in tracks:
                local_track_id = track["local_track_id"]
                previous = self._track_catalog.get(local_track_id)
                catalog_track = dict(track)
                catalog_track["first_seen_seconds"] = (
                    previous.get("first_seen_seconds", time_seconds)
                    if previous
                    else time_seconds
                )
                catalog_track["last_seen_seconds"] = time_seconds
                self._track_catalog[local_track_id] = catalog_track
            if sample_history:
                self._history.append(
                    {
                        "time_seconds": time_seconds,
                        "tracks": [
                            {
                                "local_track_id": track["local_track_id"],
                                "bbox_xyxy": list(track["bbox_xyxy"]),
                                "confidence": track["confidence"],
                            }
                            for track in tracks
                        ],
                    }
                )
            self._sequence += 1

    def refresh_frame(self) -> None:
        with self._lock:
            if self._raw_frame is None:
                return
            raw_frame = self._raw_frame.copy()
            tracks = [dict(track) for track in self._tracks]
        latest_time = max(
            (track.get("video_time_seconds", 0.0) for track in tracks),
            default=0.0,
        )
        self._publish_frame(raw_frame, tracks, latest_time, False, False)

    def _run(self) -> None:
        capture = None
        try:
            capture = cv2.VideoCapture(str(self.source))
            if not capture.isOpened():
                raise RuntimeError("Unable to open the video source")

            source_fps = float(capture.get(cv2.CAP_PROP_FPS))
            if not math.isfinite(source_fps) or source_fps <= 0:
                source_fps = 25.0
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            frame_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            frame_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self._video_metadata = {
                "fps": source_fps,
                "frame_count": max(frame_count, 0),
                "width": max(frame_width, 0),
                "height": max(frame_height, 0),
                "duration_seconds": (
                    frame_count / source_fps if frame_count > 0 else 0.0
                ),
            }
            tracker = LocalTracker(camera_id=self.camera_id, tracker_type="bytetrack")
            self._set_status("online")

            frame_index = 0
            next_history_sample = 0.0
            while not self._stop_event.is_set():
                has_frame, frame = capture.read()
                if not has_frame:
                    if self.input_type == "upload":
                        self.update_video_duration(frame_index / source_fps)
                        self._set_status("completed")
                        return
                    raise RuntimeError("The live camera stream stopped producing frames")

                video_time = frame_index / source_fps
                tracks = tracker.track(frame)
                visible_tracks = []
                for track in tracks:
                    visible_tracks.append(
                        {
                            "camera_id": self.camera_id,
                            "local_track_id": track.local_track_id,
                            "bbox_xyxy": list(track.bbox_xyxy),
                            "confidence": track.confidence,
                            "last_seen_at": datetime.now(timezone.utc).isoformat(),
                            "video_time_seconds": video_time,
                            "_appearance": self._appearance_descriptor(
                                frame,
                                track.bbox_xyxy,
                            ),
                        }
                    )

                sample_history = video_time >= next_history_sample
                self._publish_frame(
                    frame,
                    visible_tracks,
                    video_time,
                    sample_history,
                )
                if sample_history:
                    next_history_sample = (
                        video_time + self.history_sample_interval
                    )
                frame_index += 1
        except Exception as error:
            if not self._stop_event.is_set():
                logger.exception("Camera feed %s failed", self.camera_id)
                self._set_status("error", str(error))
        finally:
            if capture is not None:
                capture.release()

    @staticmethod
    def _appearance_descriptor(
        frame,
        bbox_xyxy: tuple[float, float, float, float],
    ) -> list[float] | None:
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = (
            int(round(coordinate)) for coordinate in bbox_xyxy
        )
        x1, x2 = max(0, x1), min(width, x2)
        y1, y2 = max(0, y1), min(height, y2)
        if x2 - x1 < 12 or y2 - y1 < 24:
            return None

        hsv = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
        midpoint = hsv.shape[0] // 2
        descriptor: list[float] = []
        for region in (hsv[:midpoint], hsv[midpoint:]):
            histogram = cv2.calcHist(
                [region],
                [0, 1],
                None,
                [18, 8],
                [0, 180, 0, 256],
            )
            cv2.normalize(histogram, histogram, norm_type=cv2.NORM_L1)
            descriptor.extend(float(value) for value in histogram.flatten())
        return descriptor

    @staticmethod
    def _draw_track(
        frame,
        local_track_id: int,
        bbox_xyxy: list[float],
        global_track_id: str | None,
    ) -> None:
        x1, y1, x2, y2 = (
            int(round(coordinate)) for coordinate in bbox_xyxy
        )
        color = (0, 220, 255) if global_track_id else (0, 200, 0)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = (
            f"TARGET {global_track_id} / ID {local_track_id}"
            if global_track_id
            else f"Person ID {local_track_id}"
        )
        cv2.putText(
            frame,
            label,
            (x1, max(y1 - 8, 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
            cv2.LINE_AA,
        )


class CameraFeedManager:
    def __init__(self, cameras: CameraManager = camera_manager):
        self.camera_manager = cameras
        self._lock = threading.RLock()
        self._feeds: dict[str, CameraFeed] = {}
        self._associations: dict[str, dict[str, int]] = {}
        self._local_to_global: dict[tuple[str, int], str] = {}
        self._association_orders: dict[tuple[str, int], int] = {}
        self._appearance_templates: dict[str, dict[str, list[float]]] = {}
        self._next_global_id = 1
        self._next_association_order = 1
        self._next_feed_order = 1
        self._selected_global_id: str | None = None

    def add_feed(
        self,
        camera_id: str,
        source: str | Path,
        input_type: Literal["upload", "rtsp"],
    ) -> CameraFeed:
        with self._lock:
            old_feed = self._feeds.pop(camera_id, None)
            self._clear_camera_associations(camera_id)
        if old_feed is not None:
            old_feed.stop()

        with self._lock:
            feed_order = self._next_feed_order
            self._next_feed_order += 1
        feed = CameraFeed(camera_id, source, input_type, self, feed_order)
        with self._lock:
            self._feeds[camera_id] = feed
        feed.start()
        return feed

    def remove_feed(self, camera_id: str) -> bool:
        with self._lock:
            feed = self._feeds.pop(camera_id, None)
            self._clear_camera_associations(camera_id)
        if feed is None:
            return False
        feed.stop()
        self.camera_manager.mark_unconfigured(camera_id)
        return True

    def get_feed(self, camera_id: str) -> CameraFeed | None:
        with self._lock:
            return self._feeds.get(camera_id)

    def _update_feed_status(
        self,
        feed: CameraFeed,
        status: str,
        error: str | None,
    ) -> None:
        with self._lock:
            if self._feeds.get(feed.camera_id) is feed:
                self.camera_manager.update_status(feed.camera_id, status, error)

    def get_camera_tracks(self, camera_id: str) -> list[dict]:
        feed = self.get_feed(camera_id)
        if feed is None:
            return []
        tracks = (
            feed.track_catalog()
            if feed.input_type == "upload"
            else feed.tracks()
        )
        for track in tracks:
            track["global_track_id"] = self.global_id_for(
                camera_id, track["local_track_id"]
            )
        return [self._public_track(track) for track in tracks]

    def video_path(self, camera_id: str) -> Path | None:
        feed = self.get_feed(camera_id)
        return feed.video_path() if feed is not None else None

    def video_metadata(self, camera_id: str) -> dict[str, float | int] | None:
        feed = self.get_feed(camera_id)
        if feed is None or feed.input_type != "upload":
            return None
        return feed.video_metadata()

    def tracks_at(self, camera_id: str, time_seconds: float) -> list[dict]:
        feed = self.get_feed(camera_id)
        if feed is None or feed.input_type != "upload":
            return []
        tracks = feed.tracks_at(time_seconds)
        for track in tracks:
            track["camera_id"] = camera_id
            track["global_track_id"] = self.global_id_for(
                camera_id,
                track["local_track_id"],
            )
        return tracks

    def track_timeline(self, global_track_id: str) -> dict:
        with self._lock:
            if global_track_id not in self._associations:
                raise KeyError(f"Unknown global_track_id: {global_track_id}")
            feeds = dict(self._feeds)
            processing = any(
                feed.input_type == "upload"
                and feed.status() in {"starting", "online"}
                for feed in feeds.values()
            )
            mappings = [
                (camera_id, local_track_id, self._association_orders.get(
                    (camera_id, local_track_id), 0
                ))
                for (camera_id, local_track_id), assigned_global_id
                in self._local_to_global.items()
                if assigned_global_id == global_track_id
            ]

        segments = []
        for camera_id, local_track_id, association_order in mappings:
            feed = feeds.get(camera_id)
            if feed is None or feed.input_type != "upload":
                continue
            camera = self.camera_manager.get_camera(camera_id)
            for start_seconds, end_seconds in feed.segments_for_track(
                local_track_id
            ):
                if end_seconds <= start_seconds:
                    continue
                segments.append(
                    {
                        "camera_id": camera_id,
                        "camera_name": camera.name if camera else camera_id,
                        "local_track_id": local_track_id,
                        "association_order": association_order,
                        "source_start_seconds": start_seconds,
                        "source_end_seconds": end_seconds,
                        "duration_seconds": end_seconds - start_seconds,
                    }
                )

        segments.sort(
            key=lambda segment: (
                segment["association_order"],
                segment["source_start_seconds"],
                segment["camera_id"],
            )
        )
        timeline_position = 0.0
        for segment in segments:
            segment["timeline_start_seconds"] = timeline_position
            timeline_position += segment["duration_seconds"]
            segment["timeline_end_seconds"] = timeline_position

        return {
            "global_track_id": global_track_id,
            "sequence_basis": "global-association-order",
            "synchronized": False,
            "processing": processing,
            "total_duration_seconds": timeline_position,
            "segments": segments,
        }

    def active_tracks(self) -> list[dict]:
        with self._lock:
            identities = {
                global_id: dict(associations)
                for global_id, associations in self._associations.items()
            }
            feeds = dict(self._feeds)

        results = []
        for global_id, associations in identities.items():
            observations = []
            for camera_id, local_track_id in associations.items():
                feed = feeds.get(camera_id)
                if feed is None:
                    continue
                available_tracks = (
                    feed.track_catalog()
                    if feed.input_type == "upload"
                    else feed.tracks()
                )
                visible = next(
                    (
                        track
                        for track in available_tracks
                        if track["local_track_id"] == local_track_id
                    ),
                    None,
                )
                if visible is not None:
                    visible["camera_id"] = camera_id
                    visible["global_track_id"] = global_id
                    observations.append(self._public_track(visible))
            status = (
                "active"
                if any(
                    feeds[observation["camera_id"]].status() == "online"
                    for observation in observations
                    if observation["camera_id"] in feeds
                )
                else "completed"
                if any(
                    feeds[observation["camera_id"]].status() == "completed"
                    for observation in observations
                    if observation["camera_id"] in feeds
                )
                else "not currently visible"
            )
            results.append(
                {
                    "global_track_id": global_id,
                    "status": status,
                    "observations": observations,
                }
            )
        return results

    def create_identity(self, camera_id: str, local_track_id: int) -> dict:
        track = self._find_track(camera_id, local_track_id)
        if track is None:
            raise ValueError("The selected local track was not found")
        key = (camera_id, local_track_id)
        appearance = track.get("_appearance") if track else None
        with self._lock:
            existing = self._local_to_global.get(key)
            if existing is not None:
                raise ValueError("This local track is already assigned to a target")
            global_id = f"GT-{self._next_global_id:04d}"
            self._next_global_id += 1
            self._associations[global_id] = {camera_id: local_track_id}
            self._local_to_global[key] = global_id
            self._association_orders[key] = self._next_association_order
            self._next_association_order += 1
            if appearance:
                self._appearance_templates[global_id] = {
                    camera_id: appearance,
                }
            self._selected_global_id = global_id
        self._refresh_camera(camera_id)
        self._auto_associate_existing_feeds(exclude_camera_id=camera_id)
        return {"global_track_id": global_id, "camera_id": camera_id}

    def associate(
        self,
        global_track_id: str,
        camera_id: str,
        local_track_id: int,
    ) -> dict:
        track = self._find_track(camera_id, local_track_id)
        if track is None:
            raise ValueError("The selected local track was not found")
        key = (camera_id, local_track_id)
        appearance = track.get("_appearance") if track else None
        with self._lock:
            if global_track_id not in self._associations:
                raise KeyError(f"Unknown global_track_id: {global_track_id}")
            assigned_global_id = self._local_to_global.get(key)
            if assigned_global_id is not None:
                if assigned_global_id == global_track_id:
                    if appearance:
                        self._appearance_templates.setdefault(
                            global_track_id, {}
                        )[camera_id] = appearance
                    return {
                        "global_track_id": global_track_id,
                        "camera_id": camera_id,
                        "local_track_id": local_track_id,
                    }
                raise ValueError("This local track is already assigned to another target")
            previous_local_track_id = self._associations[global_track_id].get(camera_id)
            if previous_local_track_id is not None:
                if self._is_visible(camera_id, previous_local_track_id):
                    raise ValueError(
                        "This target already has a visible confirmed track in this camera"
                    )
            self._associations[global_track_id][camera_id] = local_track_id
            self._local_to_global[key] = global_track_id
            self._association_orders.setdefault(
                key,
                self._next_association_order,
            )
            self._next_association_order += 1
            if appearance:
                self._appearance_templates.setdefault(
                    global_track_id, {}
                )[camera_id] = appearance
        self._refresh_camera(camera_id)
        self._auto_associate_existing_feeds(exclude_camera_id=camera_id)
        return {
            "global_track_id": global_track_id,
            "camera_id": camera_id,
            "local_track_id": local_track_id,
        }

    def auto_associate(
        self,
        camera_id: str,
        tracks: list[dict],
    ) -> list[tuple[str, int]]:
        linked: list[tuple[str, int]] = []
        with self._lock:
            candidates = [
                track
                for track in tracks
                if (camera_id, track["local_track_id"])
                not in self._local_to_global
                and track.get("_appearance")
            ]
            if not candidates:
                return linked

            visible_ids = {track["local_track_id"] for track in tracks}
            target_scores: dict[str, dict[int, float]] = {}
            for global_id, associations in self._associations.items():
                current_track_id = associations.get(camera_id)
                if current_track_id in visible_ids:
                    continue
                templates = self._appearance_templates.get(global_id, {})
                if not templates:
                    continue

                scores: dict[int, float] = {}
                for track in candidates:
                    descriptor = track["_appearance"]
                    scores[track["local_track_id"]] = max(
                        self._appearance_similarity(descriptor, template)
                        for template in templates.values()
                    )
                target_scores[global_id] = scores

            if not target_scores:
                return linked

            track_scores: dict[int, list[tuple[str, float]]] = {}
            for global_id, scores in target_scores.items():
                for local_track_id, score in scores.items():
                    track_scores.setdefault(local_track_id, []).append(
                        (global_id, score)
                    )

            best_for_track: dict[int, tuple[str, float, float]] = {}
            for local_track_id, scores in track_scores.items():
                scores.sort(key=lambda item: item[1], reverse=True)
                runner_up = scores[1][1] if len(scores) > 1 else 0.0
                global_id, score = scores[0]
                best_for_track[local_track_id] = (
                    global_id,
                    score,
                    score - runner_up,
                )

            best_for_target: dict[str, tuple[int, float, float]] = {}
            for global_id, scores in target_scores.items():
                ranked_tracks = sorted(
                    scores.items(),
                    key=lambda item: item[1],
                    reverse=True,
                )
                if not ranked_tracks:
                    continue
                runner_up = ranked_tracks[1][1] if len(ranked_tracks) > 1 else 0.0
                local_track_id, score = ranked_tracks[0]
                best_for_target[global_id] = (
                    local_track_id,
                    score,
                    score - runner_up,
                )

            for local_track_id, (global_id, score, target_margin) in best_for_track.items():
                target_winner = best_for_target.get(global_id)
                if (
                    score < 0.88
                    or target_margin < 0.08
                    or target_winner is None
                    or target_winner[0] != local_track_id
                    or target_winner[2] < 0.08
                ):
                    continue

                self._associations[global_id][camera_id] = local_track_id
                key = (camera_id, local_track_id)
                self._local_to_global[key] = global_id
                self._association_orders.setdefault(
                    key,
                    self._next_association_order,
                )
                self._next_association_order += 1
                matched_track = next(
                    track
                    for track in candidates
                    if track["local_track_id"] == local_track_id
                )
                self._appearance_templates.setdefault(global_id, {})[
                    camera_id
                ] = matched_track["_appearance"]
                linked.append((global_id, local_track_id))
        return linked

    def select_identity(self, global_track_id: str) -> None:
        with self._lock:
            if global_track_id not in self._associations:
                raise KeyError(f"Unknown global_track_id: {global_track_id}")
            self._selected_global_id = global_track_id

    def selected_camera(self) -> str | None:
        with self._lock:
            global_id = self._selected_global_id
            associations = (
                dict(self._associations.get(global_id, {}))
                if global_id is not None
                else {}
            )
            feeds = dict(self._feeds)

        visible = []
        for camera_id, local_track_id in associations.items():
            feed = feeds.get(camera_id)
            if feed is None:
                continue
            available_tracks = (
                feed.track_catalog()
                if feed.input_type == "upload"
                else feed.tracks()
            )
            for track in available_tracks:
                if track["local_track_id"] == local_track_id:
                    visible.append(track)
        if not visible:
            return None
        return max(visible, key=lambda track: track["last_seen_at"])["camera_id"]

    def global_id_for(self, camera_id: str, local_track_id: int) -> str | None:
        with self._lock:
            return self._local_to_global.get((camera_id, local_track_id))

    def _refresh_camera(self, camera_id: str) -> None:
        feed = self.get_feed(camera_id)
        if feed is not None:
            feed.refresh_frame()

    def _is_visible(self, camera_id: str, local_track_id: int) -> bool:
        feed = self.get_feed(camera_id)
        if feed is None:
            return False
        return any(
            track["local_track_id"] == local_track_id
            for track in feed.tracks()
        )

    def _find_track(self, camera_id: str, local_track_id: int) -> dict | None:
        feed = self.get_feed(camera_id)
        if feed is None:
            return None
        tracks = (
            feed.track_catalog()
            if feed.input_type == "upload"
            else feed.tracks()
        )
        return next(
            (
                track
                for track in tracks
                if track["local_track_id"] == local_track_id
            ),
            None,
        )

    def _auto_associate_existing_feeds(self, exclude_camera_id: str) -> None:
        with self._lock:
            feeds = dict(self._feeds)
        for camera_id, feed in feeds.items():
            if camera_id == exclude_camera_id:
                continue
            available_tracks = (
                feed.track_catalog()
                if feed.input_type == "upload"
                else feed.tracks()
            )
            linked = self.auto_associate(camera_id, available_tracks)
            if linked:
                self._refresh_camera(camera_id)

    @staticmethod
    def _appearance_similarity(
        left: list[float],
        right: list[float],
    ) -> float:
        half_histogram_size = 18 * 8
        if len(left) != half_histogram_size * 2 or len(right) != len(left):
            return 0.0
        distances = []
        for start in (0, half_histogram_size):
            left_histogram = np.asarray(
                left[start : start + half_histogram_size],
                dtype=np.float32,
            )
            right_histogram = np.asarray(
                right[start : start + half_histogram_size],
                dtype=np.float32,
            )
            distances.append(
                cv2.compareHist(
                    left_histogram,
                    right_histogram,
                    cv2.HISTCMP_BHATTACHARYYA,
                )
            )
        return 1.0 - sum(distances) / len(distances)

    @staticmethod
    def _public_track(track: dict) -> dict:
        return {
            key: value
            for key, value in track.items()
            if not key.startswith("_")
        }

    def _clear_camera_associations(self, camera_id: str) -> None:
        for key in list(self._local_to_global):
            if key[0] == camera_id:
                self._local_to_global.pop(key, None)
                self._association_orders.pop(key, None)
        for global_id, associations in list(self._associations.items()):
            associations.pop(camera_id, None)
            templates = self._appearance_templates.get(global_id)
            if templates is not None:
                templates.pop(camera_id, None)
            if not associations:
                self._associations.pop(global_id, None)
                self._appearance_templates.pop(global_id, None)
                if self._selected_global_id == global_id:
                    self._selected_global_id = None


camera_feed_manager = CameraFeedManager()
