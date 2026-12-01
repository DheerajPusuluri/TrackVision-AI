import unittest
from unittest.mock import patch

import cv2
import numpy as np

from ai_engine.detector import Detection
from ai_engine.visualizer import draw_detections


class DrawDetectionsTests(unittest.TestCase):
    def test_draws_boxes_and_confidence_without_modifying_input(self) -> None:
        image = np.zeros((60, 60, 3), dtype=np.uint8)
        detection = Detection((10.0, 10.0, 40.0, 40.0), 0.94)

        with patch(
            "ai_engine.visualizer.cv2.putText", wraps=cv2.putText
        ) as put_text:
            annotated = draw_detections(image, [detection])

        self.assertIsNot(annotated, image)
        self.assertTrue(np.array_equal(image, np.zeros_like(image)))
        self.assertTrue(np.array_equal(annotated[10, 20], [0, 255, 0]))
        self.assertFalse(np.array_equal(annotated, image))
        self.assertEqual(put_text.call_args.args[1], "Person 0.94")

    def test_empty_detections_returns_an_unchanged_copy(self) -> None:
        image = np.zeros((20, 30, 3), dtype=np.uint8)

        annotated = draw_detections(image, [])

        self.assertIsNot(annotated, image)
        self.assertTrue(np.array_equal(annotated, image))

    def test_rejects_non_bgr_images(self) -> None:
        with self.assertRaises(ValueError):
            draw_detections(np.zeros((20, 30), dtype=np.uint8), [])


if __name__ == "__main__":
    unittest.main()
