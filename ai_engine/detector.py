from dataclasses import dataclass
from typing import TypeAlias

import numpy as np
from ultralytics import YOLO


BoundingBox: TypeAlias = tuple[float, float, float, float]


@dataclass(frozen=True)
class Detection:
    bbox_xyxy: BoundingBox
    confidence: float


class PersonDetector:
    def __init__(
        self,
        model_path: str = "yolo11n.pt",
        confidence_threshold: float = 0.25,
    ) -> None:
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0.0 and 1.0")

        self.confidence_threshold = confidence_threshold
        self.model = YOLO(model_path)

    def detect(self, frame: np.ndarray) -> list[Detection]:
        if not isinstance(frame, np.ndarray):
            raise TypeError("frame must be a NumPy image")
        if (
            frame.ndim != 3
            or frame.shape[2] != 3
            or frame.shape[0] == 0
            or frame.shape[1] == 0
        ):
            raise ValueError("frame must be a non-empty BGR image with three channels")

        results = self.model.predict(
            source=frame,
            conf=self.confidence_threshold,
            classes=[0],
            verbose=False,
        )
        if not results or results[0].boxes is None:
            return []

        detections = []
        for box in results[0].boxes:
            if int(box.cls[0].item()) != 0:
                continue
            coordinates = box.xyxy[0].tolist()
            bbox_xyxy: BoundingBox = (
                float(coordinates[0]),
                float(coordinates[1]),
                float(coordinates[2]),
                float(coordinates[3]),
            )
            detections.append(
                Detection(
                    bbox_xyxy=bbox_xyxy,
                    confidence=float(box.conf[0].item()),
                )
            )
        return detections