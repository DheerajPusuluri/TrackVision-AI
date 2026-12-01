import cv2
import numpy as np

from ai_engine.detector import Detection


def draw_detections(image: np.ndarray, detections: list[Detection]) -> np.ndarray:
    if not isinstance(image, np.ndarray):
        raise TypeError("image must be a NumPy image")
    if (
        image.ndim != 3
        or image.shape[2] != 3
        or image.shape[0] == 0
        or image.shape[1] == 0
    ):
        raise ValueError("image must be a non-empty BGR image with three channels")

    annotated_image = image.copy()
    for detection in detections:
        x1, y1, x2, y2 = (int(round(value)) for value in detection.bbox_xyxy)
        cv2.rectangle(annotated_image, (x1, y1), (x2, y2), (0, 255, 0), 2)

        label = f"Person {detection.confidence:.2f}"
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.5
        thickness = 1
        (_, text_height), baseline = cv2.getTextSize(
            label, font, font_scale, thickness
        )
        label_y = max(y1 - 6, text_height + baseline)
        cv2.putText(
            annotated_image,
            label,
            (x1, label_y),
            font,
            font_scale,
            (0, 255, 0),
            thickness,
            cv2.LINE_AA,
        )

    return annotated_image
