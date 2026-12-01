import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from time import perf_counter
from typing import Literal

import cv2

from ai_engine.detector import Detection, PersonDetector
from ai_engine.local_tracker import LocalTracker, TrackerType
from ai_engine.observation import Observation, observations_from_tracks
from ai_engine.visualizer import draw_detections


CAMERA_IDS = ("CAM_01", "CAM_02", "CAM_03", "CAM_04")


@dataclass(frozen=True)
class ProcessingReport:
    camera_id: str
    processing_status: Literal["completed", "failed"]
    frames_processed: int
    observations_generated: int
    processing_fps: float
    video_width: int | None
    video_height: int | None
    detections_found: int
    error: str | None = None


class VideoProcessor:
    def __init__(
        self,
        camera_id: str,
        model_path: str = "yolo11n.pt",
        confidence_threshold: float = 0.25,
        tracker_type: TrackerType = "bytetrack",
        detector: PersonDetector | None = None,
        tracker: LocalTracker | None = None,
    ) -> None:
        if camera_id not in CAMERA_IDS:
            raise ValueError(f"camera_id must be one of {', '.join(CAMERA_IDS)}")
        if tracker is not None and tracker.camera_id != camera_id:
            raise ValueError("tracker camera_id must match the configured camera_id")

        self.camera_id = camera_id
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        self.tracker_type = tracker_type
        self.detector = detector
        self.tracker = tracker

    def _get_components(self) -> tuple[PersonDetector, LocalTracker]:
        if self.detector is None:
            self.detector = PersonDetector(
                model_path=self.model_path,
                confidence_threshold=self.confidence_threshold,
            )
        if self.tracker is None:
            self.tracker = LocalTracker(
                camera_id=self.camera_id,
                model_path=self.model_path,
                confidence_threshold=self.confidence_threshold,
                tracker_type=self.tracker_type,
            )
        return self.detector, self.tracker

    def process_video(
        self,
        input_video_path: str | Path,
        output_video_path: str | Path,
        observations_json_path: str | Path,
    ) -> ProcessingReport:
        input_path = Path(input_video_path)
        output_path = Path(output_video_path)
        observations_path = Path(observations_json_path)
        processing_started = perf_counter()
        if input_path.resolve() in (output_path.resolve(), observations_path.resolve()):
            return self._report(
                "failed",
                0,
                0,
                0,
                None,
                None,
                "input and output paths must differ",
                processing_started,
            )
        if output_path.resolve() == observations_path.resolve():
            return self._report(
                "failed",
                0,
                0,
                0,
                None,
                None,
                "video and JSON output paths must differ",
                processing_started,
            )

        capture = None
        writer = None
        frames_processed = 0
        detections_found = 0
        observations: list[Observation] = []
        video_width: int | None = None
        video_height: int | None = None
        try:
            capture = cv2.VideoCapture(str(input_path))
            if not capture.isOpened():
                return self._report(
                    "failed",
                    frames_processed,
                    len(observations),
                    detections_found,
                    video_width,
                    video_height,
                    f"could not open input video: {input_path}",
                    processing_started,
                )

            source_fps = float(capture.get(cv2.CAP_PROP_FPS))
            raw_width = float(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            raw_height = float(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            if (
                not all(
                    isfinite(value)
                    for value in (source_fps, raw_width, raw_height)
                )
                or source_fps <= 0
                or raw_width <= 0
                or raw_height <= 0
            ):
                return self._report(
                    "failed",
                    frames_processed,
                    len(observations),
                    detections_found,
                    video_width,
                    video_height,
                    "input video has invalid FPS or dimensions",
                    processing_started,
                )
            video_width = int(raw_width)
            video_height = int(raw_height)

            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(
                str(output_path),
                fourcc,
                source_fps,
                (video_width, video_height),
            )
            if not writer.isOpened():
                return self._report(
                    "failed",
                    frames_processed,
                    len(observations),
                    detections_found,
                    video_width,
                    video_height,
                    f"could not create output video: {output_path}",
                    processing_started,
                )

            detector, tracker = self._get_components()
            processing_started = perf_counter()
            while True:
                has_frame, frame = capture.read()
                if not has_frame:
                    break

                detections = detector.detect(frame)
                detections_found += len(detections)
                tracks = tracker.track(frame)
                observations.extend(
                    observations_from_tracks(
                        tracks,
                        camera_id=self.camera_id,
                        frame_id=frames_processed,
                    )
                )

                tracked_detections = [
                    Detection(track.bbox_xyxy, track.confidence) for track in tracks
                ]
                annotated_frame = draw_detections(frame, tracked_detections)
                for track in tracks:
                    x1, y1, _, _ = (
                        int(round(coordinate)) for coordinate in track.bbox_xyxy
                    )
                    cv2.putText(
                        annotated_frame,
                        f"ID {track.local_track_id}",
                        (x1, max(y1 + 20, 20)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (0, 255, 0),
                        2,
                        cv2.LINE_AA,
                    )

                writer.write(annotated_frame)
                frames_processed += 1

            if frames_processed == 0:
                return self._report(
                    "failed",
                    frames_processed,
                    len(observations),
                    detections_found,
                    video_width,
                    video_height,
                    "input video contains no readable frames",
                    processing_started,
                )

            with observations_path.open("w", encoding="utf-8") as output_file:
                json.dump(
                    [observation.to_dict() for observation in observations],
                    output_file,
                    indent=2,
                )

            return self._report(
                "completed",
                frames_processed,
                len(observations),
                detections_found,
                video_width,
                video_height,
                processing_started=processing_started,
            )
        except (OSError, cv2.error) as error:
            return self._report(
                "failed",
                frames_processed,
                len(observations),
                detections_found,
                video_width,
                video_height,
                str(error),
                processing_started,
            )
        finally:
            try:
                if capture is not None:
                    capture.release()
            finally:
                if writer is not None:
                    writer.release()

    def _report(
        self,
        status: Literal["completed", "failed"],
        frames_processed: int,
        observations_generated: int,
        detections_found: int,
        video_width: int | None,
        video_height: int | None,
        error: str | None = None,
        processing_started: float | None = None,
    ) -> ProcessingReport:
        elapsed = (
            perf_counter() - processing_started
            if processing_started is not None
            else 0.0
        )
        processing_fps = frames_processed / elapsed if elapsed > 0 else 0.0
        return ProcessingReport(
            camera_id=self.camera_id,
            processing_status=status,
            frames_processed=frames_processed,
            observations_generated=observations_generated,
            processing_fps=processing_fps,
            video_width=video_width,
            video_height=video_height,
            detections_found=detections_found,
            error=error,
        )
